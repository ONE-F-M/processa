"""Measure the PR reads a coding-agent run_tests row whose status is tests_not_run as "none matched", not as unreadable."""

import frappe

MEASURE = "Testing Agent: Measure the PR"
STATUS_OLD = '_res.get("status") not in ("tests_passed", "tests_failed")'
STATUS_NEW = '_res.get("status") not in ("tests_passed", "tests_failed", "tests_not_run")'
NONE_OLD = 'elif "no tests ran" in _out.lower():'
NONE_NEW = 'elif _res["status"] == "tests_not_run" or "no tests ran" in _out.lower():'


def measure(script):
	if not script or "tests_not_run" in script or script.count(STATUS_OLD) != 1 or script.count(NONE_OLD) != 1:
		return None
	return script.replace(STATUS_OLD, STATUS_NEW).replace(NONE_OLD, NONE_NEW)


def execute():
	if frappe.db.exists("Server Script", MEASURE):
		new = measure(frappe.db.get_value("Server Script", MEASURE, "script"))
		if new:
			frappe.db.set_value("Server Script", MEASURE, "script", new)
