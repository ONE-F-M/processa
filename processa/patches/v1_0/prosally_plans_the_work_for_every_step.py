# Copyright (c) 2026, one-fm and contributors
"""ProsAlly plans the forms and scripts a map still needs once the map is applied.

Adds the BUILD_ALL intent to the classifier script and its two prompts, and adds one baseline eval case.
A site without the agent is left alone and a second run changes nothing.
"""

import json

import frappe

from processa.patches.v1_0 import prosally_step_context_library
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_sends_a_script_step_to_logix import CLASSIFY
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import edit_prompt
from processa.patches.v1_0.seed_prosally_baseline_suite import AGENT_ID, BASE_ASSERTIONS, SHAPE, SUITE_TITLE
from processa.patches.v1_0.seed_prosally_route_and_constraint_cases import _calls

MARKER = "BUILD_ALL"
CASE_TITLE = "An applied map gets a work plan and one question for the unclear step"

LOAD = (
	'_brief = import_script("ProsAlly: Lib Brief Size")\n',
	'_brief = import_script("ProsAlly: Lib Brief Size")\n_plan_lib = import_script("ProsAlly: Lib Step Context")\n',
)
PLAN = (
	"\nif call:\n",
	"""
_plan = _plan_lib.work_plan_output(context_docname, turn, confirmed)
if _plan:
    update_turn(context_docname, intent="BUILD_ALL", confirmed=True, output=_plan, done=True)
    result["intent"] = "BUILD_ALL"
    result["next"] = "finalize"
elif call:
""",
)
ALLOWED = (
	'frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP"})',
	'frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP", "BUILD_ALL"})',
)
BRANCH = (
	'    elif intent == "SCRIPT_FOR_STEP":\n',
	"""    elif intent == "BUILD_ALL":
        update_turn(context_docname, output=_plan_lib.work_plan_output(context_docname, turn, "BUILD_ALL"), done=True)
        result["next"] = "finalize"
    elif intent == "SCRIPT_FOR_STEP":
""",
)
RULE = (
	'- CRITICAL: When the user asks to "fix warnings"',
	"- CRITICAL: When the user asks to plan or build the forms and scripts for every step of the map, for example "
	'"Plan the work for every step", classify as BUILD_ALL. A request that names one step stays SCRIPT_FOR_STEP.\n'
	'- CRITICAL: When the user asks to "fix warnings"',
)
SCHEMA = ("|SCRIPT_FOR_STEP|", "|SCRIPT_FOR_STEP|BUILD_ALL|")
NO_SUMMARY = ("COMPARE, SCRIPT_FOR_STEP, ", "COMPARE, SCRIPT_FOR_STEP, BUILD_ALL, ")

CASE_MAP = (
	'<?xml version="1.0" encoding="UTF-8"?>'
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="Definitions_1">'
	'<bpmn:process id="Process_1" name="Leave Request" isExecutable="true">'
	'<bpmn:startEvent id="start" name="Leave needed" />'
	'<bpmn:userTask id="submit" name="Submit Leave Form" />'
	'<bpmn:scriptTask id="validate" name="Validate Leave" />'
	'<bpmn:scriptTask id="notify" name="Notify Employee" />'
	'<bpmn:endEvent id="end" name="Leave recorded" />'
	'<bpmn:sequenceFlow id="f1" sourceRef="start" targetRef="submit" />'
	'<bpmn:sequenceFlow id="f2" sourceRef="submit" targetRef="validate" />'
	'<bpmn:sequenceFlow id="f3" sourceRef="validate" targetRef="notify" />'
	'<bpmn:sequenceFlow id="f4" sourceRef="notify" targetRef="end" />'
	"</bpmn:process></bpmn:definitions>"
)
CASE_PROMPT = (
	"Plan the work for every step. Submit Leave Form takes the leave dates. "
	"Validate Leave rejects leave that starts in the past."
)


def execute():
	agent, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	if not agent:
		return
	prosally_step_context_library.execute()
	if frappe.db.exists("Server Script", CLASSIFY):
		apply_edits("Server Script", CLASSIFY, "script", (LOAD, PLAN, ALLOWED, BRANCH), MARKER)
	for sub_agent_id in ("intent_classifier", "intent_classifier_2"):
		edit_prompt(agent, sub_agent_id, (RULE, SCHEMA, NO_SUMMARY), MARKER)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
	if process_model:
		add_eval_case(agent, process_model)


def add_eval_case(agent: str, process_model: str) -> None:
	suite = frappe.db.get_value("AI Eval Suite", {"agent_configuration": agent, "title": SUITE_TITLE}, "name")
	if not suite:
		return
	if frappe.db.exists("AI Eval Case", {"suite": suite, "title": CASE_TITLE}):
		return
	case = frappe.new_doc("AI Eval Case")
	case.suite = suite
	case.title = CASE_TITLE
	case.case_type = "Trajectory"
	case.process_model = process_model
	case.bpmn_id = SHAPE
	case.input_user_prompt = CASE_PROMPT
	case.input_context = json.dumps({"current_xml": CASE_MAP, "confirmed_action": "BUILD_ALL"})
	case.set(
		"assertions",
		[
			*BASE_ASSERTIONS,
			{"assertion_type": "no_tool_call", "value": "generate_process, modify_process"},
			{"assertion_type": "regex", "value": "3 steps need a form or a script"},
			{"assertion_type": "regex", "value": "what should Notify Employee do"},
		],
	)
	case.set("expected_tool_calls", _calls("classify_intent"))
	case.insert(ignore_permissions=True)  # patch: seeded eval case
