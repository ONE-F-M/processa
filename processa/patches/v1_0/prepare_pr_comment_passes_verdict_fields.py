"""Testing Agent: Prepare PR Comment passes the verdict's checked, failing_assertion and reason_kind on to the comment.

The script rebuilt each verdict entry with only criterion, result, evidence and video_url, so the three optional fields that Compute
Verdict now adds never reached post_pr_comment and the comment could not show them. It now copies each of them across when the entry
has it. An entry without them is built exactly as before."""

import frappe

NAME = "Testing Agent: Prepare PR Comment"
ANCHOR = """result["comment_verdict_json"] = json.dumps([
    {"criterion": v.get("criterion"), "result": v.get("result"), "evidence": v.get("reason") or "", "video_url": _links.get(_id(v.get("criterion")))}
    for v in _verdict
])
"""
REPLACEMENT = """def _row(v):
    _r = {"criterion": v.get("criterion"), "result": v.get("result"), "evidence": v.get("reason") or "", "video_url": _links.get(_id(v.get("criterion")))}
    for _k in ("checked", "failing_assertion", "reason_kind"):
        if v.get(_k):
            _r[_k] = v[_k]
    return _r


result["comment_verdict_json"] = json.dumps([_row(v) for v in _verdict])
"""


def patched(script):
	"""The script with the fields passed on, or None when it already does, or is not the text this expects."""
	if not script or "reason_kind" in script or ANCHOR not in script:
		return None
	return script.replace(ANCHOR, REPLACEMENT)


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	new = patched(script)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
