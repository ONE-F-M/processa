"""The Testing Agent checks a unit-test criterion with the pull request's own tests.

A criterion about a unit test used to end as "Could not test" (label unit_test: no running site shows it). Now:

- the sandbox command run_pr_tests runs the tests that cover the PR's changed files on the head site (the agent_sandbox connector gets
  the operation, the session command gets the kind, a finished run settles to completed with the status pr_tests_run);
- "Measure the PR" keeps the label but counts a unit_test criterion as testable, and the instruction names it and says to call
  run_pr_tests instead of writing a spec;
- "Compute Verdict" decides it from the last run_pr_tests: a failing test is a Fail; passing tests are a Pass only when the PR itself adds
  or changes a test (existing tests that pass do not prove a new criterion); no covering test file, or tests not run, is "Could not test"
  with the reason;
- the map's Tools box gets a run_pr_tests tool, and both Testing Agent prompts say when to call it.

A stored text is left alone when it already has the change or lacks the line the change goes on (edited by hand)."""

import frappe

from processa.patches.v1_0.add_agent_sandbox_run_tests_and_pull_request_operations import CONNECTOR
from processa.patches.v1_0.add_agent_sandbox_spec_operations import OPERATIONS as SPEC_OPERATIONS

MEASURE = "Testing Agent: Measure the PR"
VERDICT = "Testing Agent: Compute Verdict"
MAP = "Testing Agent v1"
AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")

OPERATION = {
	**next(op for op in SPEC_OPERATIONS if op["value"] == "run_specs"),
	"value": "run_pr_tests",
	"label": "Run the pull request's unit tests",
	"description": (
		"Run the tests that cover the pull request's changed files on the site started on the pull request head, and report whether "
		"the pull request itself adds or changes a test. Call it after run_specs. Fails with 'prepare the site first' if the site was "
		"not prepared. Parks until the sandbox answers."
	),
	"output": {
		"run": "The Agent Sandbox Run record tracking this dispatch",
		"state": "Final state: completed or failed",
		"result": "outcome (passed, failed or no_tests), the modules run, the failing tests, and the test files the pull request changed",
	},
}

# Each pair is (old text, new text); the old text must appear exactly once in the stored script.
MEASURE_EDITS = (
	('_skip = [t for t in _tri if t["label"] not in ("ui", "api")]\n', '_skip = [t for t in _tri if t["label"] not in ("ui", "api", "unit_test")]\n'),
	('"reason": "" if _label in ("ui", "api") else "Not tested: "', '"reason": "" if _label in ("ui", "api", "unit_test") else "Not tested: "'),
	(
		'for t in _skip) + "."\n',
		'for t in _skip) + "."\n'
		'_unit_ids = [t["id"] for t in _tri if t["label"] == "unit_test"]\n'
		"if _unit_ids:\n"
		'    result["instruction"] = (result.get("instruction") or task_data.get("instruction") or "") + "\\n\\nChecked by the pull request\'s '
		'own unit tests, not by a spec: " + ", ".join(_unit_ids) + ". Write no spec for them; after prepare_site and checkout_pr_head, '
		'call run_pr_tests once."\n',
	),
)

UNIT_RESULT = '''# The PR's own unit tests, from the last run_pr_tests on this instance.
_unit = {}
if instance:
    _unit_rows = frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name, "action": "run_pr_tests"}, fields=["result"], order_by="creation desc", limit_page_length=1)
    if _unit_rows and _unit_rows[0].result:
        _unit = frappe.parse_json(_unit_rows[0].result) or {}

'''
UNIT_ANCHOR = "# The assertion lines each spec states for a criterion"
CHAIN_OLD = '''    if _tri and _tri["label"] not in ("ui", "api"):
        _res, _why, _is_own = "Could not test", _tri["reason"], False
        _kind = "not_testable"
'''
CHAIN_NEW = '''    if _tri and _tri["label"] == "unit_test":
        if not _unit:
            _res, _why, _is_own, _kind = "Could not test", "The pull request's unit tests were not run.", True, "agent_failure"
        elif _unit.get("outcome") == "failed":
            _res, _is_own = "Fail", False
            _fail = ", ".join((_unit.get("failing") or [])[:3]) or "a unit test"
            _why = "A unit test failed on the PR head: " + _fail
        elif _unit.get("outcome") == "no_tests":
            _res, _why, _is_own, _kind = "Could not test", "No test file covers the changed files.", False, "not_testable"
        elif not _unit.get("tests_changed"):
            _res, _is_own, _kind = "Could not test", False, "not_testable"
            _why = "The tests that cover the changed files pass, but the pull request adds or changes none, so they do not prove this criterion."
        else:
            _res, _is_own = "Pass", False
            _why = "The pull request's own tests pass on the head (" + ", ".join(_unit.get("modules") or [])[:150] + "); it changes " + ", ".join(_unit["tests_changed"][:3]) + "."
    elif _tri and _tri["label"] not in ("ui", "api"):
        _res, _why, _is_own = "Could not test", _tri["reason"], False
        _kind = "not_testable"
'''

BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5f. A criterion named as checked by the pull request's own unit tests needs no spec: after prepare_site and checkout_pr_head"
	" (and after run_specs, if you ran specs), call run_pr_tests once and report what it returns. The tests share the head site."
)

TOOL_ANCHOR = '<scriptTask id="trigger_job"'
SHAPE_ANCHOR = "</bpmndi:BPMNPlane>"
TOOL = (
	'<serviceTask id="run_pr_tests" name="Run the PR\'s unit tests" ns1:serviceType="connector" ns1:connectorId="agent_sandbox" '
	'ns1:operation="run_pr_tests" ns1:connectorParams="{&quot;target_app&quot;: &quot;{{ task_data.target_app }}&quot;, '
	'&quot;git_branch&quot;: &quot;{{ task_data.base_branch }}&quot;, &quot;work_item_description&quot;: '
	'&quot;{{ task_data.work_item_description }}&quot;, &quot;run_id&quot;: &quot;{{ task_data.run_id }}&quot;}" '
	'ns1:failOnError="true" ns1:aiToolParams="{&quot;properties&quot;: {}, &quot;required&quot;: []}">\n'
	"        <documentation>Run the tests that cover the pull request's changed files on the head site and report whether the pull request "
	"adds or changes a test. Use it for a criterion named as checked by the PR's own unit tests; call it after run_specs.</documentation>\n"
	"      </serviceTask>\n      "
)
SHAPE = (
	'<bpmndi:BPMNShape id="BPMNShape_run_pr_tests" bpmnElement="run_pr_tests">\n        <ns4:Bounds x="400" y="810" width="150" height="80"/>\n'
	"      </bpmndi:BPMNShape>\n    "
)


def edit_all(text, edits):
	"""The text with every (old, new) pair applied, or None when any old text is not there exactly once (or it was already applied)."""
	if not text or any(text.count(old) != 1 for old, _new in edits):
		return None
	for old, new in edits:
		text = text.replace(old, new)
	return text


def measure(script):
	return None if script and "_unit_ids" in script else edit_all(script, MEASURE_EDITS)


def verdict(script):
	if not script or "_unit_rows" in script:
		return None
	return edit_all(script, ((UNIT_ANCHOR, UNIT_RESULT + UNIT_ANCHOR), (CHAIN_OLD, CHAIN_NEW)))


def prompt(text):
	return None if not text or STEP in text else edit_all(text, ((BEFORE, STEP + BEFORE),))


def map_xml(xml):
	return None if not xml or 'id="run_pr_tests"' in xml else edit_all(xml, ((TOOL_ANCHOR, TOOL + TOOL_ANCHOR), (SHAPE_ANCHOR, SHAPE + SHAPE_ANCHOR)))


def execute():
	from processa.processa_connectors.seed import import_operation

	if frappe.db.exists("BPMN Connector", CONNECTOR):
		import_operation(CONNECTOR, OPERATION, 20)
	for doctype, name, field, change in (
		("Server Script", MEASURE, "script", measure),
		("Server Script", VERDICT, "script", verdict),
		("BPMN Process Model", MAP, "bpmn_xml", map_xml),
		*(("AI Agent Configuration", agent, "system_prompt", prompt) for agent in AGENTS),
	):
		if frappe.db.exists(doctype, name):
			new = change(frappe.db.get_value(doctype, name, field))
			if new:
				frappe.db.set_value(doctype, name, field, new)
