# Copyright (c) 2026, one-fm and contributors
"""ProsAlly sends a request for the form of one named step to Docu.

Adds the FORM_FOR_STEP intent to the classifier script and its two prompts, approves the changed scripts on the
agent's map, and adds one baseline eval case. A site without the agent is left alone and a second run changes nothing.
"""

import json

import frappe

from processa.patches.v1_0 import prosally_step_context_library
from processa.patches.v1_0.prosally_sends_a_script_step_to_logix import (
	AGENT_ID,
	BASE_ASSERTIONS,
	CLASSIFY,
	MAP_XML,
	SHAPE,
	SUITE_TITLE,
	_approve,
	_calls,
	apply_edits,
	edit_prompt,
	task_scripts,
)

MARKER = "FORM_FOR_STEP"
REASON = "ProsAlly sends a form request for one step to Docu."
CASE_TITLE = "A form request for one named step goes to Docu, with nothing drawn"

ALLOWED = (
	'frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP"})',
	'frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP", "FORM_FOR_STEP"})',
)
BRANCH = (
	'    elif intent == "SCRIPT_FOR_STEP":\n',
	"""    elif intent == "FORM_FOR_STEP":
        update_turn(
            context_docname,
            output=import_script("ProsAlly: Lib Step Context").form_step_output(context_docname, turn.get("diagram_name") or "", message, data.get("step") or ""),
            done=True,
        )
        result["next"] = "finalize"
    elif intent == "SCRIPT_FOR_STEP":
""",
)
RULE = (
	"- CRITICAL: When the user asks for the script of one named step",
	"- CRITICAL: When the user asks for the form of one named step, for a change to that step's form, or for a client "
	'script or a list view on that step\'s form, for example "Add a form for Apply for Leave", classify as '
	'FORM_FOR_STEP and add "step": "<the step name>" to the JSON. A request for a server script stays '
	"SCRIPT_FOR_STEP.\n"
	"- CRITICAL: When the user asks for the script of one named step",
)
SCHEMA = ("|DIAGNOSE|SCRIPT_FOR_STEP|", "|DIAGNOSE|SCRIPT_FOR_STEP|FORM_FOR_STEP|")
NO_SUMMARY = (
	"IRRELEVANT, COMPARE, SCRIPT_FOR_STEP, ",
	"IRRELEVANT, COMPARE, SCRIPT_FOR_STEP, FORM_FOR_STEP, ",
)


def execute():
	agent, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	if not agent:
		return
	prosally_step_context_library.execute()
	if frappe.db.exists("Server Script", CLASSIFY):
		apply_edits("Server Script", CLASSIFY, "script", (ALLOWED, BRANCH), MARKER)
	for sub_agent_id in ("intent_classifier", "intent_classifier_2"):
		edit_prompt(agent, sub_agent_id, (RULE, SCHEMA, NO_SUMMARY), MARKER)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
	if process_model:
		approve_scripts(process_model)
		add_eval_case(agent, process_model)


def approve_scripts(process_model: str) -> None:
	model = frappe.db.get_value(
		"BPMN Process Model", process_model, ["bpmn_xml", "process_name"], as_dict=True
	)
	if not model.process_name:
		return
	for task_id, name in task_scripts(model.bpmn_xml).items():
		if name in (CLASSIFY, prosally_step_context_library.LIBRARY):
			_approve(model.process_name, task_id, name, REASON)


def add_eval_case(agent: str, process_model: str) -> None:
	suite = frappe.db.get_value("AI Eval Suite", {"agent_configuration": agent, "title": SUITE_TITLE}, "name")
	if not suite:
		return
	if frappe.db.exists("AI Eval Case", {"suite": suite, "title": CASE_TITLE}):
		return
	frappe.get_doc(
		{
			"doctype": "AI Eval Case",
			"suite": suite,
			"title": CASE_TITLE,
			"case_type": "Trajectory",
			"process_model": process_model,
			"bpmn_id": SHAPE,
			"input_user_prompt": "Add a form for Apply for Leave with employee, from date, to date and reason",
			"input_context": json.dumps({"current_xml": MAP_XML}),
			"assertions": [
				*BASE_ASSERTIONS,
				{"assertion_type": "no_tool_call", "value": "generate_process, modify_process"},
				{"assertion_type": "regex", "value": "Apply for Leave"},
				{"assertion_type": "regex", "value": "Docu"},
			],
			"expected_tool_calls": _calls("classify_intent"),
		}
	).insert(ignore_permissions=True)
