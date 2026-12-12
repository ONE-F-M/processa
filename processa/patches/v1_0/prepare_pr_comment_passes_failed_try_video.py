"""Testing Agent: Prepare PR Comment sends the failed try's video link of a flaky criterion on to the comment.

The upload entry for a failed try carries attempt "failed". It is kept apart from the passed try's link, so the two never overwrite each other."""

import frappe

NAME = "Testing Agent: Prepare PR Comment"

LINKS_OLD = """_links = {}
_checks = {}
"""
LINKS_NEW = """_links = {}
_failed_links = {}
_checks = {}
"""
UPLOAD_OLD = """            if _u.get("url"):
                _links[_id(_u.get("criterion"))] = _u["url"]
"""
UPLOAD_NEW = """            if _u.get("url"):
                (_failed_links if _u.get("attempt") == "failed" else _links)[_id(_u.get("criterion"))] = _u["url"]
"""
ROW_OLD = """    _how = _checks.get(_id(v.get("criterion")))
"""
ROW_NEW = """    if _failed_links.get(_id(v.get("criterion"))):
        _r["failed_video_url"] = _failed_links[_id(v.get("criterion"))]
    _how = _checks.get(_id(v.get("criterion")))
"""

EDITS = ((LINKS_OLD, LINKS_NEW), (UPLOAD_OLD, UPLOAD_NEW), (ROW_OLD, ROW_NEW))


def script(text):
	"""The script with the failed try's link passed on, or None when it already is, or is not the text this expects."""
	if not text or "_failed_links" in text or any(text.count(old) != 1 for old, _ in EDITS):
		return None
	for old, new in EDITS:
		text = text.replace(old, new)
	return text


def execute():
	text = frappe.db.get_value("Server Script", NAME, "script")
	new = script(text)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
