"""Dev Agent Write A2A Result reads tests_passed from the run row's test_outcome, so a run with no matching test file is null, not passed."""

import frappe

SCRIPT = "Dev Agent Write A2A Result"
EDITS = (
	('fields=["state", "pr_url", "error_message", "request_payload"],', 'fields=["state", "pr_url", "error_message", "request_payload", "test_outcome"],'),
	("_tests_passed = None\n", "_tests_passed = None\n_test_outcome = None\n"),
	(
		'        _tests_passed = _run.state == "completed"\n',
		"        _test_outcome = _run.test_outcome or None\n"
		'        _tests_passed = {"Passed": True, "Failed": False, "Not Run": None}.get(_run.test_outcome, _run.state == "completed")\n',
	),
	(
		'"tests_passed": _tests_passed, "failure": _failure}',
		'"tests_passed": _tests_passed, "test_outcome": _test_outcome, "failure": _failure}',
	),
)


def script(text):
	if not text or "test_outcome" in text or any(text.count(old) != 1 for old, _new in EDITS):
		return None
	for old, new in EDITS:
		text = text.replace(old, new)
	return text


def execute():
	if frappe.db.exists("Server Script", SCRIPT):
		new = script(frappe.db.get_value("Server Script", SCRIPT, "script"))
		if new:
			frappe.db.set_value("Server Script", SCRIPT, "script", new)
