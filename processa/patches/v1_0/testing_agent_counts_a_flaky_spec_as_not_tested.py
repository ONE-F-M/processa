"""Testing Agent: Compute Verdict gives a criterion whose spec failed once and passed on the rerun Could not test, never Pass.

A flaky head spec no longer counts as passed, and a flaky base spec no longer counts as "also passes on the base"."""

import frappe

NAME = "Testing Agent: Compute Verdict"

SKIPPED_OLD = """    elif not [s for s in _states if s in ("passed", "flaky")]:
"""
SKIPPED_NEW = """    elif "flaky" in _states:
        _res, _why, _is_own, _kind = "Could not test", "Failed once, passed on the rerun.", False, "flaky"
    elif "passed" not in _states:
"""
BASE_OLD = """    elif _b and [e for e in _b if e.get("status") in ("passed", "flaky")]:
"""
BASE_NEW = """    elif _b and [e for e in _b if e.get("status") == "passed"]:
"""
NOTE_OLD = """ + (" One spec was flaky." if "flaky" in _states else "")"""

EDITS = ((SKIPPED_OLD, SKIPPED_NEW), (BASE_OLD, BASE_NEW), (NOTE_OLD, ""))


def script(text):
	"""The script with a flaky spec read as Could not test, or None when it already is, or is not the text this expects."""
	if not text or SKIPPED_NEW in text or any(text.count(old) != 1 for old, _ in EDITS):
		return None
	for old, new in EDITS:
		text = text.replace(old, new)
	return text


def execute():
	text = frappe.db.get_value("Server Script", NAME, "script")
	new = script(text)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
