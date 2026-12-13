"""The Testing Agent and the coding agents say why a run stopped, and the Work Item comment says who acts next.

Stored Server Scripts change, each by exact-anchor replace; one that already has the change, or lacks an anchor, is left alone:

- Testing Agent: Compute Verdict: a Could not test caused by the run gets reason_detail from a fixed list, and a failed
  prepare_site or checkout_pr_head makes it environment with the step's error;
- Testing Agent Write A2A Result, Dev Agent Write A2A Result, Frontend Agent: Answer the Caller and Mobile App Agent: Answer
  the Caller: a run with no report names its last step and why it stopped, from the run records;
- Testing Agent: Prepare PR Comment passes reason_detail on; Testing Agent: Comment on the Work Item lists the reasons, names the
  assignee and says what to do next.

The scripts import processa.agents_sandbox.stop_reason, so each script task that does gets an approval shipped by this patch."""

import frappe

from processa.ai_agent_security.code_checks.script_gate import script_task_sources
from processa.ai_agent_security.code_checks.script_validator import NOT_APPROVABLE, inspect_script
from processa.patches.v1_0.approve_live_script_tasks import approve

IMPORT = "from processa.agents_sandbox import stop_reason"
MARKER = "stop_reason"


def _no_report(old_text, label, report_expression, verdict):
	new = f'{IMPORT}\n\n_text = {report_expression} or stop_reason.no_report_text(context_docname, "{label}", {verdict})\n'
	return [(f'_text = {report_expression} or "{old_text}"\n', new)]


EDITS = {
	"Testing Agent: Compute Verdict": [
		(
			'import re\n\n_criteria = task_data.get("criteria") or []\n',
			f'import re\n\n{IMPORT}\n\n_criteria = task_data.get("criteria") or []\n',
		),
		(
			"verdict = []\n_own = 0\n",
			'verdict = []\n_own = 0\n_facts = stop_reason.run_facts(instance.name, task_data.get("replay_errors")) if instance else {}\n',
		),
		('    _kind = ""\n    _fail = ""\n', '    _kind = ""\n    _detail = ""\n    _fail = ""\n'),
		(
			'            _res, _why, _is_own, _kind = "Could not test", "The pull request\'s unit tests were not run.", True, "agent_failure"\n',
			'            _res, _is_own = "Could not test", True\n'
			'            _kind, _detail, _why = stop_reason.explain(_facts, _id, "The pull request\'s unit tests were not run.")\n',
		),
		(
			'        _res, _why, _is_own = "Could not test", "No spec ran for this criterion.", True\n        _kind = "agent_failure"\n',
			'        _res, _is_own = "Could not test", True\n'
			'        _kind, _detail, _why = stop_reason.explain(_facts, _id, "No spec ran for this criterion.")\n',
		),
		(
			'        _res, _why, _is_own = "Could not test", "All of its specs were skipped.", True\n        _kind = "agent_failure"\n',
			'        _res, _is_own = "Could not test", True\n'
			'        _kind, _detail, _why = stop_reason.explain(_facts, _id, "All of its specs were skipped.")\n',
		),
		(
			'        _res, _why, _is_own = "Could not test", "Its changed-behavior spec also passes on the base code, so it does not prove the change.", True\n'
			'        _kind = "agent_failure"\n',
			'        _res, _is_own, _kind = "Could not test", True, "agent_failure"\n'
			'        _detail = "spec also passes on the base"\n'
			'        _why = "Its changed-behavior spec also passes on the base code, so it does not prove the change."\n',
		),
		(
			'    if _kind:\n        _entry["reason_kind"] = _kind\n',
			'    if _kind:\n        _entry["reason_kind"] = _kind\n    if _detail:\n        _entry["reason_detail"] = _detail\n',
		),
	],
	"Testing Agent Write A2A Result": _no_report(
		"The Testing Agent finished but produced no report.",
		"Testing Agent",
		'(testing_agent_report or "").strip()',
		'task_data.get("verdict")',
	),
	"Dev Agent Write A2A Result": _no_report(
		"The Dev Agent finished but produced no report.",
		"Dev Agent",
		'(dev_agent_result or "").strip()',
		"None",
	),
	"Frontend Agent: Answer the Caller": _no_report(
		"The Frontend Agent finished but produced no report.",
		"Frontend Agent",
		'(task_data.get("ai_result") or "").strip()',
		"None",
	),
	"Mobile App Agent: Answer the Caller": _no_report(
		"The Mobile App Agent finished but produced no report.",
		"Mobile App Agent",
		'(task_data.get("ai_result") or "").strip()',
		"None",
	),
	"Testing Agent: Prepare PR Comment": [
		(
			'for _k in ("checked", "failing_assertion", "failing_step", "reason_kind", "triage_label"):',
			'for _k in ("checked", "failing_assertion", "failing_step", "reason_kind", "reason_detail", "triage_label"):',
		),
	],
	"Testing Agent: Comment on the Work Item": [
		(
			'    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)\n',
			f"    {IMPORT}\n\n    _text += stop_reason.work_item_lines(_wi, _verdict, _overall)\n"
			'    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)\n',
		),
	],
}
# A script that already has the change: the import, or for the comment key the new field name.
DONE = {"Testing Agent: Prepare PR Comment": "reason_detail"}


def edited(script, name):
	"""The script with this record's edits, or None when it has them, or lacks an anchor, or is empty."""
	if not script or DONE.get(name, MARKER) in script:
		return None
	edits = EDITS[name]
	if any(script.count(old) != 1 for old, _ in edits):
		return None
	for old, new in edits:
		script = script.replace(old, new)
	return script


def execute():
	for name in EDITS:
		if frappe.db.exists("Server Script", name) and (
			new := edited(frappe.db.get_value("Server Script", name, "script"), name)
		):
			frappe.db.set_value("Server Script", name, "script", new)
	_approve_imports()


def _approve_imports():
	for model in frappe.get_all(
		"BPMN Process Model", filters={"is_active": 1}, fields=["process_name", "bpmn_xml"]
	):
		if not model.process_name:
			continue
		for label, code, allowed, bpmn_id, server_script in script_task_sources(
			model.bpmn_xml, model.process_name
		):
			if server_script not in EDITS or not [
				f for f in inspect_script(code, allowed) if f["category"] not in NOT_APPROVABLE
			]:
				continue
			asked = {
				"process_name": model.process_name,
				"script_task": bpmn_id,
				"server_script": server_script,
				"status": "Approved",
			}
			if not frappe.db.exists("Script Approval Request", asked):
				approve(model.process_name, bpmn_id, label, server_script)
