"""Compute Verdict says "environment" when a spec skipped itself because the test site lacks the data it needs.

The earlier patch (verdict_carries_checked_failing_and_kind) gave every "Could not test" a reason_kind of "not_testable" when a spec
reported it could not run, and never "environment". A spec now skips itself with test.skip(!row, 'environment: <what is missing>')
and the sandbox reports that as could_not_test with the reason. This patch makes Compute Verdict call such a reason "environment".
A failure is never "environment", and every other reason keeps its kind. It changes one line of the stored script, and does nothing
when the script does not have the earlier patch, already has this one, or was edited by hand."""

import frappe

NAME = "Testing Agent: Compute Verdict"
OLD = """        _kind = "not_testable"\n"""
NEW = """        _kind = "environment" if str(_why).strip().lower().startswith("environment") else "not_testable"\n"""


def patched(script):
	"""The script with the one line changed, or None when it is not the text this expects."""
	if not script or NEW in script or script.count(OLD) != 1:
		return None
	return script.replace(OLD, NEW)


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	new = patched(script)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
