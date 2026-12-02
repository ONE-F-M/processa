"""Compute Verdict hands the PR comment what was checked, the failing assertion and why a criterion could not be tested.

Each verdict entry carried only the criterion, the result and one line of reason. The comment could not show a developer what a
criterion's spec asserted, what exactly failed, or whether "Could not test" meant "this cannot be tested here" or "the run did not
produce a check". Compute Verdict now adds, when it has them, three optional fields to each entry:

- "checked": the "// ASSERT ACn: ..." lines of the criterion's specs (up to 10, 200 characters each), tags included;
- "failing_assertion": for a Fail, the spec's failing assertion text, which holds Expected and Received;
- "reason_kind": for a Could not test, "not_testable" when a spec reported that it cannot run here, else "agent_failure" (no spec ran,
  every spec was skipped, or the changed-behavior spec also passes on the base). "environment" is not set: nothing in the run tells a
  missing-data failure from a product failure yet.

The verdict itself (Pass, Fail, Could not test) and the existing reason text are not touched. It needs the patch that added "_asserted"
to the script; without it nothing changes."""

import frappe

NAME = "Testing Agent: Compute Verdict"
ANCHOR_STATES = """    _states = [e.get("status") for e in _h]\n"""
ANCHOR_NO_SPEC = (
	"""        _res, _why, _is_own = "Could not test", "No spec ran for this criterion.", True\n"""
)
ANCHOR_CANNOT = """        _why = next((e.get("reason") for e in _h if e.get("status") == "could_not_test" and e.get("reason")), "It cannot be tested here.")\n"""
ANCHOR_FAILED = """        _why = next((e.get("failing_assertion") for e in _h if e.get("status") == "failed" and e.get("failing_assertion")), "A spec failed on the PR head.")\n"""
ANCHOR_SKIPPED = (
	"""        _res, _why, _is_own = "Could not test", "All of its specs were skipped.", True\n"""
)
ANCHOR_ALSO_BASE = """        _res, _why, _is_own = "Could not test", "Its changed-behavior spec also passes on the base code, so it does not prove the change.", True\n"""
ANCHOR_APPEND = """    verdict.append({"criterion": _c, "result": _res, "reason": _why})\n"""

AFTER = {
	ANCHOR_STATES: """    _kind = ""
    _fail = ""
""",
	ANCHOR_NO_SPEC: """        _kind = "agent_failure"
""",
	ANCHOR_CANNOT: """        _kind = "not_testable"
""",
	ANCHOR_FAILED: """        _fail = next((e.get("failing_assertion") for e in _h if e.get("status") == "failed" and e.get("failing_assertion")), "")
""",
	ANCHOR_SKIPPED: """        _kind = "agent_failure"
""",
	ANCHOR_ALSO_BASE: """        _kind = "agent_failure"
""",
}
APPEND = """    _entry = {"criterion": _c, "result": _res, "reason": _why}
    _checked = [_l[:200] for _l in (_asserted.get(_id) or [])[:10]]
    if _checked:
        _entry["checked"] = _checked
    if _fail:
        _entry["failing_assertion"] = _fail
    if _kind:
        _entry["reason_kind"] = _kind
    verdict.append(_entry)
"""


def patched(script):
	"""The script with the three fields added, or None when it already has them, lacks "_asserted", or is not the text this expects."""
	if not script or "reason_kind" in script or "_asserted" not in script:
		return None
	if any(anchor not in script for anchor in (*AFTER, ANCHOR_APPEND)):
		return None
	for anchor, addition in AFTER.items():
		script = script.replace(anchor, anchor + addition)
	return script.replace(ANCHOR_APPEND, APPEND)


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	new = patched(script)
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
