"""Testing Agent: Prepare PR Comment passes how each criterion was checked on to the comment.

upload_videos now answers with "checks": per criterion, kind "ui" with each assertion's text and its time in the video (t_start), or kind
"api" when the criterion was checked only through the API and so has no video. The script already reads that answer for the video links;
it now also copies the criterion's entry into the comment row as "how_checked". A row for a criterion the answer does not mention, or an
answer from an older sandbox that has no "checks", is built exactly as before. It needs the patch that passes the verdict's checked,
failing_assertion and reason_kind (prepare_pr_comment_passes_verdict_fields); without it nothing changes."""

import frappe

NAME = "Testing Agent: Prepare PR Comment"
ANCHOR_LINKS = "_links = {}\nif instance:\n"
ANCHOR_LOOP = """        for _u in (frappe.parse_json(_rows[0].result) or {}).get("uploads") or []:\n"""
ANCHOR_RETURN = """            _r[_k] = v[_k]\n    return _r\n"""

LINKS = "_links = {}\n_checks = {}\nif instance:\n"
LOOP = (
	"""        _checks = {_id(_k): _v for _k, _v in ((frappe.parse_json(_rows[0].result) or {}).get("checks") or {}).items() if isinstance(_v, dict)}\n"""
	+ ANCHOR_LOOP
)
RETURN = """            _r[_k] = v[_k]
    _how = _checks.get(_id(v.get("criterion")))
    if _how:
        _r["how_checked"] = _how
    return _r
"""


def patched(script):
	"""The script with how_checked added, or None when it already has it, or is not the text this expects."""
	if not script or "how_checked" in script:
		return None
	if any(anchor not in script for anchor in (ANCHOR_LINKS, ANCHOR_LOOP, ANCHOR_RETURN)):
		return None
	return script.replace(ANCHOR_LINKS, LINKS).replace(ANCHOR_LOOP, LOOP).replace(ANCHOR_RETURN, RETURN)


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	new = patched(script)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
