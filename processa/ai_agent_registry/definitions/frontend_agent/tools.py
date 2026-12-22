# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""
The only things the Frontend Agent cannot do from a Server Script.

WHY THIS MODULE IS AS SMALL AS IT IS
------------------------------------
Every BPMN Script Task passes ``processa.ai_agent_security.code_checks.script_validator.deep_inspect_script``,
which lets a script use ``os``, ``glob``, ``pathlib``, ``subprocess``, ``shutil``,
``tempfile``, ``requests`` or the ``open()`` builtin only under an approved Script
Import Category. That is the ONLY reason anything here is Python. The test applied to every function below was not "is
this easier in Python" but "does the gate make it impossible in a script" — and
whatever failed that test went back into the tool script, where a process owner
can see and change it.

So this holds no policy. It does not know which file types the agent may edit,
which constructs are forbidden in generated markup, what the house rules are,
which apps are ours, or how a pull request should read. It walks, reads, runs a
child process, and returns raw structure. Same posture as
``definitions/lucrusher/tools.py``, and for the same reason: logic that lives in Python
is invisible in the diagram and needs a developer and a deploy to change.

The one exception is ``resolve``. Containment is a security boundary and has to
be decided in one place, atomically, after symlinks are resolved — a script that
assembled the same check out of three primitives could be talked out of one of
them.

NEVER RAISES
------------
Every function returns a dict or a plain value and swallows its own failures.
Each is called from inside an LLM tool loop, where an exception ends the turn
rather than informing it.
"""

from __future__ import annotations

import os

import frappe

# Bounds, not policy: these stop a single call exhausting memory or wedging the
# worker. What the agent is ALLOWED to touch is decided in the tool scripts.
MAX_READ_BYTES = 400_000

# Containment. A path that escapes the apps tree, or reaches generated output or
# vendored code, is refused here rather than anywhere else.
READABLE_EXT = frozenset({".vue", ".js", ".ts", ".css", ".scss", ".html", ".json", ".cjs", ".md", ".py"})
EXCLUDED_PARTS = ("node_modules", "/dist/", "/public/frontend/", "/public/one_ai/",
                  "__pycache__", "/.git/", "site_config.json")


# ── paths ────────────────────────────────────────────────────────────────────
def apps_root() -> str:
	"""Absolute path to the bench's ``apps/`` directory."""
	return os.path.abspath(os.path.join(frappe.get_app_path("frappe"), "..", ".."))


def relative(abs_path: str) -> str:
	"""``apps/``-relative form of an absolute path."""
	return os.path.relpath(abs_path, apps_root()).replace(os.sep, "/")


def resolve(path: str) -> tuple:
	"""Resolve a path relative to ``apps/``, or explain the refusal.

	Returns ``(abs_path, "")`` when the path is inside ``apps/``, carries a
	readable extension and is not generated or vendored; ``("", reason)``
	otherwise.

	Symlinks are resolved BEFORE the containment check — a link pointing out of
	the tree is the obvious way past a prefix test. This is the agent's security
	boundary and is deliberately one indivisible function.
	"""
	if not path or not isinstance(path, str):
		return "", "No path was given."
	root = os.path.realpath(apps_root())
	candidate = os.path.realpath(os.path.join(apps_root(), path.lstrip("/")))
	if not candidate.startswith(root + os.sep):
		return "", f"Refusing to touch {path!r}: it resolves outside the apps directory."
	ext = os.path.splitext(candidate)[1].lower()
	if ext not in READABLE_EXT:
		return "", (f"Refusing to touch {path!r}: {ext or 'no extension'} is not a readable "
		            f"file type here.")
	probe = candidate.replace(os.sep, "/") + "/"
	for part in EXCLUDED_PARTS:
		if part in probe:
			return "", f"Refusing to touch {path!r}: it is generated, vendored or out of scope."
	return candidate, ""


def read_text(path: str) -> dict:
	"""Whole-file read, bounded. Slicing and presentation belong to the caller."""
	abs_path, refusal = resolve(path)
	if refusal:
		return {"ok": False, "error": refusal}
	if not os.path.isfile(abs_path):
		return {"ok": False, "error": f"{path} does not exist."}
	try:
		size = os.path.getsize(abs_path)
		with open(abs_path, "r", encoding="utf-8", errors="replace") as fh:
			text = fh.read(MAX_READ_BYTES)
	except Exception as exc:  # noqa: BLE001
		return {"ok": False, "error": f"Could not read {path}: {exc}"}
	return {"ok": True, "path": relative(abs_path), "content": text,
	        "truncated": size > MAX_READ_BYTES}


def list_dir(path: str) -> list:
	"""Entry names in a directory under ``apps/``. Empty when it is not there."""
	candidate = os.path.realpath(os.path.join(apps_root(), (path or "").lstrip("/")))
	if not candidate.startswith(os.path.realpath(apps_root()) + os.sep):
		return []
	try:
		return sorted(os.listdir(candidate))
	except Exception:  # noqa: BLE001
		return []


def list_files(apps=None, exts=None, limit: int = 20000) -> list:
	"""``apps/``-relative paths of files under ``apps`` with one of ``exts``."""
	root = apps_root()
	roots = []
	for app in (apps or []):
		if "/" in app or ".." in app:
			continue
		roots.append(os.path.join(root, app))
	wanted = set()
	for ext in (exts or []):
		wanted.add(ext if ext.startswith(".") else "." + ext)

	found = []
	for base in roots:
		if not os.path.isdir(base):
			continue
		for dirpath, dirnames, filenames in os.walk(base):
			dirnames[:] = [d for d in dirnames
			               if d not in ("node_modules", "__pycache__", ".git", "dist")]
			probe = dirpath.replace(os.sep, "/") + "/"
			skip = False
			for part in EXCLUDED_PARTS:
				if part in probe:
					skip = True
					break
			if skip:
				continue
			for name in filenames:
				if not wanted or os.path.splitext(name)[1].lower() in wanted:
					found.append(relative(os.path.join(dirpath, name)))
					if len(found) >= limit:
						return found
	return found


def app_repo(app: str) -> str:
	"""``owner/repo`` from the app's git remote, or ""."""
	from processa.api.customization_repo import repo_for_app

	try:
		return repo_for_app(app) or ""
	except Exception:  # noqa: BLE001
		return ""
