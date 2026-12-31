# Copyright (c) 2026, one-fm and contributors
"""ProsAlly reads "do not" lines as limits on a change, and does the clear parts when one part names nothing."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_confirms_executable_or_not import add_eval_case
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_request_limits.py"
TOOL = "ProsAlly \u2013 Tool Classify Intent v2"

SKIP = """    skipped = ""
    _asked_for = _stage_lib.without_limits(message)
    if named_ghost and intent in _ACTION_INTENTS and _stage_lib.clear_parts_beside(current_xml, _asked_for, named_ghost["named"][0]):
        skipped, named_ghost = named_ghost["named"][0], None
        _leave = "\\n\\nLeave out \\"" + skipped + "\\": it is not on the diagram. List it in skipped with that reason and do the rest."
        update_turn(context_docname, user_text=message + _leave)
"""
TOOL_EDITS = (
	(
		'edited = None if (confirmed or no_draw or turn.get("declined_action"))',
		'limits_only = None if confirmed else _stage_lib.only_limits_output(turn.get("user_text") or "")\n'
		'edited = None if (limits_only or confirmed or no_draw or turn.get("declined_action"))',
	),
	(
		'if call:\n    update_turn(context_docname, intent=call["intent"]',
		"if limits_only:\n"
		'    update_turn(context_docname, intent="CLARIFY", confirmed=False, output=limits_only, done=True)\n'
		'    result["intent"] = "CLARIFY"\n'
		'    result["next"] = "finalize"\n'
		'elif call:\n    update_turn(context_docname, intent=call["intent"]',
	),
	(
		"unapplied_proposal(context_docname, current_xml, message)",
		"unapplied_proposal(context_docname, current_xml, _stage_lib.without_limits(message))",
	),
	("_scope_texts = [message]\n", "_scope_texts = [_stage_lib.without_limits(message)]\n"),
	(
		"    if named_ghost and intent in _ACTION_INTENTS:\n",
		SKIP + "    if named_ghost and intent in _ACTION_INTENTS:\n",
	),
	(
		"response_text = _replies.join_confirmation(summary, question)\n",
		"response_text = _replies.join_confirmation(summary, question)\n"
		"        if skipped:\n"
		'            _skip = frappe._("I will skip {0}: it is not on the diagram.").format(_replies.quoted(skipped))\n'
		'            response_text = _skip + "\\n\\n" + response_text\n',
	),
)

CLASSIFIER_ANCHOR = "- Anything outside process modelling scope is IRRELEVANT."
CLASSIFIER_NEW = (
	"- CRITICAL: A sentence or clause starting with do not, don't, never or without limits the change and is never "
	"the request. Choose the intent from the rest of the message, keep the limit in the summary, and never ask or "
	"offer to do what it forbids.\n" + CLASSIFIER_ANCHOR
)

CASE = {
	"title": "A do-not line limits the edits and is not the request",
	"input_user_prompt": (
		"Do ONLY these on the current diagram: (a) rename the end event to 'Complaint closed'; (b) rename "
		"'Close as Resolved' to 'Close as Resolved (enter Resolution)'. Do not re-add any 'Closing Note present?' gateway."
	),
	"regex": "(?i)rename",
}


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().lstrip()
	anchor = "def _squash("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Stage Replies",
		"script",
		((anchor, functions + anchor),),
		"def without_limits(",
	)
	apply_edits("Server Script", TOOL, "script", TOOL_EDITS, "only_limits_output")
	edit_prompt(agent, "intent_classifier", ((CLASSIFIER_ANCHOR, CLASSIFIER_NEW),), "is never the request")
	add_eval_case(CASE)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
