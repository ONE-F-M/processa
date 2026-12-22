# Copyright (c) 2026, one-fm and contributors
"""Which app and GitHub repository carry a DocType's customizations."""

import os

import frappe


def app_for_doctype(dt: str) -> str | None:
	module = frappe.db.get_value("DocType", dt, "module")
	if not module:
		return None
	return frappe.local.module_app.get(frappe.scrub(module))


def customization_app_for_doctype(dt: str) -> str | None:
	"""The app whose SOURCE should carry this DocType's customizations.

	Not the same question as "who owns the DocType". A Custom Field on Employee is
	owned by one_fm — erpnext knows nothing about it — and every one of the 108
	customization modules in one_fm targets a DocType belonging to erpnext, hrms,
	frappe, helpdesk or lending. Routing by owning app therefore aimed every
	customization PR at an upstream repository (``frappe/erpnext``,
	``frappe/hrms``): not a fork, the public project.

	So the customization app from Processa Settings wins, EXCEPT where the DocType
	belongs to an app that is itself ours — processa's own doctypes are customized
	in processa, not exported into one_fm. "Ours" is decided by the configured
	app's git owner, so this needs no hardcoded list of repositories.

	Falls back to the owning app when nothing is configured, preserving the old
	behaviour for a site that has not filled the field in.
	"""
	owning = app_for_doctype(dt)
	configured = (frappe.get_cached_value("Processa Settings", None, "customization_app") or "").strip()
	if not configured:
		return owning
	if owning and owning != configured and same_owner(owning, configured):
		return owning
	return configured


def same_owner(app_a: str, app_b: str) -> bool:
	"""True when both apps' git remotes sit under the same GitHub owner."""
	repo_a, repo_b = repo_for_app(app_a), repo_for_app(app_b)
	if not repo_a or not repo_b:
		return False
	return repo_a.split("/")[0].lower() == repo_b.split("/")[0].lower()


def allowed_repo_owners() -> tuple:
	"""The GitHub owner(s) a customization PR may target.

	Derived from the configured customization app's own remote rather than
	hardcoded, so a fork or a renamed organisation needs no code change.
	"""
	configured = (frappe.get_cached_value("Processa Settings", None, "customization_app") or "").strip()
	repo = repo_for_app(configured) if configured else None
	return (repo.split("/")[0],) if repo else ()


def repo_for_app(app: str) -> str | None:
	"""Derive "owner/repo" from the app's git remote (each app is its own repo)."""
	import subprocess

	repo_root = os.path.dirname(frappe.get_app_path(app))

	def _git(*args):
		try:
			out = subprocess.run(
				["git", "-C", repo_root, *args], capture_output=True, text=True, timeout=10
			)
			return out.stdout.strip() if out.returncode == 0 else ""
		except Exception:
			return ""

	# Prefer origin/upstream, then fall back to whatever remote is configured.
	url = ""
	for remote in ("origin", "upstream"):
		url = _git("remote", "get-url", remote)
		if url:
			break
	if not url:
		remotes = _git("remote").split()
		if remotes:
			url = _git("remote", "get-url", remotes[0])
	return _parse_github_repo(url)


def _parse_github_repo(url: str) -> str | None:
	"""Extract "owner/repo" from an https or ssh GitHub remote URL."""
	import re

	if not url:
		return None
	m = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url)
	return f"{m.group(1)}/{m.group(2)}" if m else None
