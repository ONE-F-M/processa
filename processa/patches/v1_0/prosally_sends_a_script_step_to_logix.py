# Copyright (c) 2026, one-fm and contributors
"""ProsAlly sends a request for the script of one named step to Logix.

Adds the SCRIPT_FOR_STEP intent to the classifier script and its two prompts, approves the changed scripts on the
agent's map, and adds one baseline eval case. A site without the agent is left alone and a second run changes nothing.
"""

import json

import frappe

from processa.patches.v1_0 import prosally_step_context_library
from processa.patches.v1_0.logix_helpers_move_to_libraries import _approve, task_scripts
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import edit_prompt
from processa.patches.v1_0.seed_prosally_baseline_suite import AGENT_ID, BASE_ASSERTIONS, SHAPE, SUITE_TITLE
from processa.patches.v1_0.seed_prosally_route_and_constraint_cases import MAP_XML, _calls

CLASSIFY = "ProsAlly \u2013 Tool Classify Intent v2"
MARKER = "SCRIPT_FOR_STEP"
REASON = "ProsAlly sends a script request for one step to Logix."
CASE_TITLE = "A script request for one named step goes to Logix, with nothing drawn"

ALLOWED = ('frozenset({"DIAGNOSE"})', 'frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP"})')
BRANCH = (
	'    elif intent == "DIAGNOSE":\n',
	"""    elif intent == "SCRIPT_FOR_STEP":
        update_turn(
            context_docname,
            output=import_script("ProsAlly: Lib Step Context").script_step_output(context_docname, turn.get("diagram_name") or "", message, (data or {}).get("step") or ""),
            done=True,
        )
        result["next"] = "finalize"
    elif intent == "DIAGNOSE":
""",
)
RULE = (
	'- CRITICAL: When the user asks to "fix warnings"',
	"- CRITICAL: When the user asks for the script of one named step, or for a change to that step's script, for example "
	'"Write the script for Validate Leave", classify as SCRIPT_FOR_STEP and add "step": "<the step name>" to the JSON. '
	"Asking why a step fails stays DIAGNOSE.\n"
	'- CRITICAL: When the user asks to "fix warnings"',
)
SCHEMA = ("|DIAGNOSE|", "|DIAGNOSE|SCRIPT_FOR_STEP|")
NO_SUMMARY = ("IRRELEVANT, COMPARE, ", "IRRELEVANT, COMPARE, SCRIPT_FOR_STEP, ")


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
	for task_id, name in task_scripts(model.bpmn_xml or "").items():
		if name in (CLASSIFY, prosally_step_context_library.LIBRARY):
			_approve(model.process_name, task_id, name, REASON)


def add_eval_case(agent: str, process_model: str) -> None:
	suite = frappe.db.get_value("AI Eval Suite", {"agent_configuration": agent, "title": SUITE_TITLE}, "name")
	if not suite or frappe.db.exists("AI Eval Case", {"suite": suite, "title": CASE_TITLE}):
		return
	case = frappe.new_doc("AI Eval Case")
	case.suite = suite
	case.title = CASE_TITLE
	case.case_type = "Trajectory"
	case.process_model = process_model
	case.bpmn_id = SHAPE
	case.input_user_prompt = (
		"Write the script for Validate Leave. Reject the request if the leave starts in the past."
	)
	case.input_context = json.dumps({"current_xml": MAP_XML})
	case.set(
		"assertions",
		[
			*BASE_ASSERTIONS,
			{"assertion_type": "no_tool_call", "value": "generate_process, modify_process"},
			{"assertion_type": "regex", "value": "Validate Leave"},
			{"assertion_type": "regex", "value": "Logix"},
		],
	)
	case.set("expected_tool_calls", _calls("classify_intent"))
	case.insert(ignore_permissions=True)  # patch: seeded eval case
