"""Testing Agent: a failed criterion carries its failing step, screenshot and trace into the PR comment, and no upload runs when no spec ran.

Compute Verdict adds failing_step to a Fail row and specs_ran to the result. Prepare PR Comment reads the screenshot and trace uploads and
the ones that did not upload, and says when no spec ran. The map skips upload_videos unless a spec ran."""

import frappe

VERDICT = "Testing Agent: Compute Verdict"
COMMENT = "Testing Agent: Prepare PR Comment"
MAP = "Testing Agent v1"

UPLOADS_OLD = """        for _u in (frappe.parse_json(_rows[0].result) or {}).get("uploads") or []:
            if _u.get("url"):
"""
UPLOADS_NEW = """        for _m in (frappe.parse_json(_rows[0].result) or {}).get("not_uploaded") or []:
            _missed.setdefault(_id(_m.get("criterion")), set()).add(_m.get("kind"))
        for _u in (frappe.parse_json(_rows[0].result) or {}).get("uploads") or []:
            if _u.get("url") and _u.get("kind") == "screenshot":
                _shots[_id(_u.get("criterion"))] = _u["url"]
            elif _u.get("url") and _u.get("kind") == "trace":
                _traces[_id(_u.get("criterion"))] = _u["url"]
            elif _u.get("url"):
"""

VERDICT_EDITS = (
	('    _fail = ""\n', '    _fail = ""\n    _step = ""\n'),
	(
		'        _fail = next((e.get("failing_assertion") for e in _h if e.get("status") == "failed" and e.get("failing_assertion")), "")\n',
		'        _fail = next((e.get("failing_assertion") for e in _h if e.get("status") == "failed" and e.get("failing_assertion")), "")\n'
		'        _step = next((e.get("failing_step") for e in _h if e.get("status") == "failed" and e.get("failing_step")), "")\n',
	),
	(
		'    if _fail:\n        _entry["failing_assertion"] = _fail\n',
		'    if _fail:\n        _entry["failing_assertion"] = _fail\n    if _step:\n        _entry["failing_step"] = _step\n',
	),
	(
		'result["could_not_test_own"] = _own\n',
		'result["could_not_test_own"] = _own\n'
		'result["specs_ran"] = bool([e for e in _head if e.get("status") in ("passed", "failed", "flaky")])\n',
	),
)

COMMENT_EDITS = (
	("_checks = {}\n", "_checks = {}\n_shots = {}\n_traces = {}\n_missed = {}\n"),
	(UPLOADS_OLD, UPLOADS_NEW),
	(
		'    for _k in ("checked", "failing_assertion", "reason_kind", "triage_label"):\n',
		'    for _k in ("checked", "failing_assertion", "failing_step", "reason_kind", "triage_label"):\n',
	),
	(
		'    _how = _checks.get(_id(v.get("criterion")))\n',
		'    _cid = _id(v.get("criterion"))\n'
		"    if _shots.get(_cid):\n"
		'        _r["screenshot_url"] = _shots[_cid]\n'
		"    if _traces.get(_cid):\n"
		'        _r["trace_url"] = _traces[_cid]\n'
		"    if _missed.get(_cid):\n"
		'        _r["not_uploaded"] = sorted(str(_k) for _k in _missed[_cid])\n'
		'    _how = _checks.get(_id(v.get("criterion")))\n',
	),
	(
		'result["videos_linked"] = len(_links)\n',
		'result["videos_linked"] = len(_links)\n'
		'if task_data.get("testable_count") and not task_data.get("specs_ran"):\n'
		'    result["comment_summary"] += " No spec ran, so no evidence was recorded."\n',
	),
)

MAP_EDITS = (
	(
		"<conditionExpression>publish == True and testable_count != 0</conditionExpression>",
		"<conditionExpression>publish == True and testable_count != 0 and specs_ran</conditionExpression>",
	),
	(
		"<conditionExpression>publish == True and testable_count == 0</conditionExpression>",
		"<conditionExpression>publish == True and (testable_count == 0 or not specs_ran)</conditionExpression>",
	),
)


def _edited(text, edits):
	"""text with every edit applied once, or None when any anchor is not there exactly once."""
	if any(text.count(old) != 1 for old, _ in edits):
		return None
	for old, new in edits:
		text = text.replace(old, new)
	return text


def verdict(script):
	"""The Compute Verdict script that reports the failing step and whether a spec ran, or None."""
	if not script or "specs_ran" in script:
		return None
	return _edited(script, VERDICT_EDITS)


def comment(script):
	"""The Prepare PR Comment script that passes the screenshot, trace and step on, or None."""
	if not script or "_shots" in script:
		return None
	return _edited(script, COMMENT_EDITS)


def bpmn(xml):
	"""The map that uploads only when a spec ran, or None."""
	if not xml or "specs_ran" in xml:
		return None
	return _edited(xml, MAP_EDITS)


def execute():
	_save("Server Script", VERDICT, "script", verdict)
	_save("Server Script", COMMENT, "script", comment)
	if _save("BPMN Process Model", MAP, "bpmn_xml", bpmn):
		from processa.api.deploy import compile_process_model

		compile_process_model(MAP)


def _save(doctype, name, field, change):
	"""Store the changed field; True when it changed."""
	if not frappe.db.exists(doctype, name):
		return False
	new = change(frappe.db.get_value(doctype, name, field))
	if new:
		frappe.db.set_value(doctype, name, field, new)
	return bool(new)
