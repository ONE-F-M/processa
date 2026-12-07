"""The Testing Agent labels a criterion about server-side behaviour api, so it is tested with HTTP calls and not sent to the browser.

"Measure the PR" labelled a criterion api only when it held api, endpoint, whitelisted, json, status code or webhook. "Submitting
without a reason throws a validation error" has none of those and no screen word, so it was labelled ui and sent to the browser, where
it was forced through a form or skipped. The api words now also include validation, throws, raises, refuses, rejects, backfills,
controller, hook, database and scheduled job. A criterion that also holds a screen word (form, page, dialog...) is still ui, and the
rules that come first (unit_test, diff_only, production_only, native_device) are not touched. Only the one line that lists the words is
changed; the stored script is left alone when it does not have that line once, already has this change, or was edited by hand."""

import frappe

NAME = "Testing Agent: Measure the PR"
OLD = '_API = re.compile(r"\\b(api|endpoint|whitelisted|json|status code|webhook)\\b", re.I)\n'
NEW = (
	'_API = re.compile(r"\\b(api|endpoint|whitelisted|json|status code|webhook|validation|validates?|validated|throws?|raises?|refus(?:es|ed)|'
	'rejects?|rejected|backfills?|controller|hooks?|database|scheduled job)\\b", re.I)\n'
)


def patched(script):
	"""The script with the one line changed, or None when it is not the text this expects."""
	if not script or NEW in script or script.count(OLD) != 1:
		return None
	return script.replace(OLD, NEW)


def execute():
	new = patched(frappe.db.get_value("Server Script", NAME, "script"))
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
