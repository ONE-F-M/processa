# Copyright (c) 2026, one-fm and contributors
"""Find the Process Implementation a BPMN Process Model being imported belongs to.

The BA site holds the link (the model is created there with process_implementation set); production
receives the model without it. The BA site is the source of truth, the local lookup is only a fallback.
"""

from __future__ import annotations

import frappe

from processa.api.editability import _ba_creds, _get_editable_implementation_local

BA_TIMEOUT_SECONDS = 10
BA_ROW_LIMIT = 50


def ba_sync_enabled() -> bool:
	"""True when Processa Settings → Enable BA Sync is on."""
	return bool(frappe.db.get_single_value("Processa Settings", "enable_ba_sync"))


def _implementation_exists(name: str) -> bool:
	return bool(name) and bool(frappe.db.exists("Process Implementation", name))


def _is_active_implementation(name: str) -> bool:
	"""True when the Process Implementation exists here and its workflow state is Active."""
	if not name:
		return False
	return frappe.db.get_value("Process Implementation", name, "workflow_state") == "Active"


def _as_rows(data) -> list[dict]:
	"""Rows from a reportview.get answer, which is either a list of dicts or {keys, values}."""
	if isinstance(data, dict) and "keys" in data:
		return [dict(zip(data["keys"], values)) for values in data.get("values") or []]
	if isinstance(data, list):
		return [row for row in data if isinstance(row, dict)]
	return []


def _fetch_ba_models(process_id: str, creds: tuple[str, str, str]) -> list[dict]:
	"""Read the BPMN Process Model rows with this process_id from the BA site (name, link, modified).

	This is the only place that talks to the BA site. It raises on any failure; the caller handles it.
	Uses frappe.desk.reportview.get, not frappe.client.get_list, which returns partial data on our sites.
	"""
	import requests

	url, api_key, api_secret = creds
	resp = requests.post(
		f"{url}/api/method/frappe.desk.reportview.get",
		json={
			"doctype": "BPMN Process Model",
			"fields": ["name", "process_implementation", "modified"],
			"filters": [["process_id", "=", process_id]],
			"order_by": "modified desc",
			"start": 0,
			"page_length": BA_ROW_LIMIT,
		},
		headers={
			"Authorization": f"token {api_key}:{api_secret}",
			"Content-Type": "application/json",
		},
		timeout=BA_TIMEOUT_SECONDS,
	)
	resp.raise_for_status()
	body = resp.json()
	return _as_rows(body.get("message", body))


def _ba_candidates(rows: list[dict], title: str | None) -> list[str]:
	"""Linked Process Implementations in order of preference: the row named like the imported title, then newest."""
	linked = [row for row in rows if row.get("process_implementation")]
	linked.sort(key=lambda row: str(row.get("modified") or ""), reverse=True)
	exact = [row for row in linked if title and row.get("name") == title]
	rest = [row for row in linked if row not in exact]
	return [row["process_implementation"] for row in exact + rest]


def _log(title: str, message: str):
	frappe.log_error(title=title[:140], message=message)


def resolve_process_implementation(
	process_id: str,
	process_name: str | None,
	title: str | None = None,
	log_miss: bool = True,
	stats: dict | None = None,
	use_ba: bool = True,
) -> str | None:
	"""Return the Process Implementation for a model, or None. Never raises.

	1. The BA site, by process_id (when BA sync is on and its URL, key and secret are set).
	2. The single Active, editable Process Implementation on this site for process_name.
	A result counts only if that Process Implementation exists on this site.
	stats, when given, counts ba_unreachable and ba_no_link; use_ba=False skips step 1.
	"""
	label = title or process_id
	stats = stats if stats is not None else {}

	creds = ("", "", "")
	if use_ba and process_id:
		try:
			creds = _ba_creds()
		except Exception:
			_log(
				f"BPMN import: could not resolve Process Implementation for {label}",
				frappe.get_traceback(),
			)

	if all(creds):
		try:
			rows = _fetch_ba_models(process_id, creds)
			candidates = _ba_candidates(rows, title)
			for candidate in candidates:
				if _implementation_exists(candidate):
					return candidate
			stats["ba_no_link"] = stats.get("ba_no_link", 0) + 1
			if log_miss:
				if candidates:
					reason = f"The BA site names {', '.join(candidates)}, which does not exist on this site."
				else:
					reason = "The BA site has no Process Implementation linked to this model."
				_log(
					f"BPMN import: could not resolve Process Implementation for {label}",
					f"process_id: {process_id}\n{reason}",
				)
		except Exception:
			stats["ba_unreachable"] = stats.get("ba_unreachable", 0) + 1
			_log(
				f"BPMN import: could not resolve Process Implementation for {label}",
				f"The BA site lookup failed for process_id {process_id}.\n{frappe.get_traceback()}",
			)

	if process_name:
		try:
			local = _get_editable_implementation_local(process_name)
			if local and _implementation_exists(local.get("name")):
				return local["name"]
		except Exception:
			_log(
				f"BPMN import: could not resolve Process Implementation for {label}",
				frappe.get_traceback(),
			)

	return None
