"""The Work Item comment, its test_verdict and the A2A summary count only the testable criteria.

The pull request comment already says "N of M testable criteria passed, K not testable here" when the criteria were triaged. Two stored
scripts still counted every criterion: "Testing Agent: Comment on the Work Item" wrote "X of N criteria passed" and set test_verdict to
"Could not test" for any run with a criterion that was not testable here, and "Testing Agent Write A2A Result" wrote the same summary.
Now both leave out the criteria whose triage label is not ui or api, say how many were left out, and test_verdict is Pass when every
testable criterion passed. A Fail is still a Fail, and a criterion that could not be tested for another reason still gives Could not test.
Each script is changed in place and left alone when it is not the text this expects, already has this patch, or was edited by hand."""

import frappe

COMMENT = "Testing Agent: Comment on the Work Item"
A2A = "Testing Agent Write A2A Result"

SKIPPED = """_skipped = [v for v in _verdict if v.get("triage_label") and v["triage_label"] not in ("ui", "api")]
_testable = [v for v in _verdict if v not in _skipped]
"""

COMMENT_VERDICT_OLD = """_overall = "Could not test"
if [v for v in _verdict if v.get("result") == "Fail"]:
    _overall = "Fail"
elif _verdict and _passed == len(_verdict):
    _overall = "Pass"
"""
COMMENT_VERDICT_NEW = (
	SKIPPED
	+ """_overall = "Could not test"
if [v for v in _verdict if v.get("result") == "Fail"]:
    _overall = "Fail"
elif _testable and len([v for v in _testable if v.get("result") == "Pass"]) == len(_testable):
    _overall = "Pass"
"""
)
COMMENT_TEXT_OLD = """    _text = "<b>Testing Agent</b><br>Acceptance test: " + str(_passed) + " of " + str(len(_verdict)) + " criteria passed."\n"""
COMMENT_TEXT_NEW = """    _text = "<b>Testing Agent</b><br>Acceptance test: " + str(_passed) + " of " + (str(len(_testable)) + " testable criteria passed, " + str(len(_skipped)) + " not testable here" if _skipped else str(len(_verdict)) + " criteria passed") + "."\n"""

A2A_OLD = """_answer = {
    "text": _text,
    "summary": "Acceptance test: " + str(task_data.get("criteria_passed") or 0) + " of " + str(task_data.get("criteria_total") or 0) + " criteria passed",
"""
A2A_NEW = """_verdict = task_data.get("verdict") or []
_skipped = [v for v in _verdict if v.get("triage_label") and v["triage_label"] not in ("ui", "api")]
_summary = "Acceptance test: " + str(task_data.get("criteria_passed") or 0) + " of " + str(task_data.get("criteria_total") or 0) + " criteria passed"
if _skipped:
    _summary = "Acceptance test: " + str(task_data.get("criteria_passed") or 0) + " of " + str(len(_verdict) - len(_skipped)) + " testable criteria passed, " + str(len(_skipped)) + " not testable here"
_answer = {
    "text": _text,
    "summary": _summary,
"""

EDITS = {COMMENT: [(COMMENT_VERDICT_OLD, COMMENT_VERDICT_NEW), (COMMENT_TEXT_OLD, COMMENT_TEXT_NEW)], A2A: [(A2A_OLD, A2A_NEW)]}


def patched(script, edits):
	"""The script with every edit made, or None when one of them does not fit exactly once."""
	if not script or any(new in script for _, new in edits) or any(script.count(old) != 1 for old, _ in edits):
		return None
	for old, new in edits:
		script = script.replace(old, new)
	return script


def execute():
	for name, edits in EDITS.items():
		new = patched(frappe.db.get_value("Server Script", name, "script"), edits)
		if new:
			frappe.db.set_value("Server Script", name, "script", new)
