"""Docu and Logix stage scripts get an Approved request for the turn_signal import their progress line needs.

A task with anything else unapproved is logged and left blocked, and a second run creates nothing twice.
"""

import frappe

from processa.ai_agent_security.code_checks.script_gate import script_task_findings
from processa.patches.v1_0.agents_publish_stage_progress_and_thinking import STAGES
from processa.patches.v1_0.logix_helpers_move_to_libraries import _approve, task_scripts

PROGRESS_MODULE = "processa.processa_engine.agent_runtime.turn_signal"
REASON = "Publishes the progress line the stage script shows in the chat."


def execute():
	stages = {
		name
		for pattern in STAGES
		for name in frappe.get_all("Server Script", filters={"name": ["like", pattern]}, pluck="name")
	}
	models = frappe.get_all(
		"BPMN Process Model", filters={"is_active": 1}, fields=["bpmn_xml", "process_name"]
	)
	for model in models:
		if not (model.process_name and model.bpmn_xml):
			continue
		for task_id, name in task_scripts(model.bpmn_xml).items():
			if name in stages:
				_approve_progress_line(model.process_name, task_id, name)


def _approve_progress_line(process: str, task_id: str, server_script: str) -> None:
	code = frappe.db.get_value("Server Script", server_script, "script") or ""
	blocked = {f["name"] for f in script_task_findings(code, process, task_id, server_script)}
	if blocked == {PROGRESS_MODULE}:
		_approve(process, task_id, server_script, REASON)
	elif blocked:
		frappe.log_error(
			title="stage_scripts_progress_line_approval: script left blocked",
			message=f"{server_script} on {process} needs approval for: {', '.join(sorted(blocked))}",
		)
