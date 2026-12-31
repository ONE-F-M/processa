# Copyright (c) 2026, one-fm and contributors
"""ProsAlly takes comments on its earlier work as feedback and acknowledges them."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_confirms_executable_or_not import add_eval_case
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt, with_edits

FUNCTIONS = "prosally_feedback.py"
TOOL = "ProsAlly \u2013 Tool Classify Intent v2"

TOOL_EDITS = (
	('"CAPABILITY"})):', '"CAPABILITY", "FEEDBACK"})):'),
	(
		'    elif intent == "REVIEW":\n',
		'    elif intent == "FEEDBACK":\n'
		"        update_turn(context_docname, output=_stage_lib.feedback_output(_cfg, _hist, message), done=True)\n"
		'        result["next"] = "finalize"\n'
		'    elif intent == "REVIEW":\n',
	),
)
CLASSIFIER_ANCHOR = "- Anything outside process modelling scope is IRRELEVANT."
CLASSIFIER_NEW = (
	"- CRITICAL: A message that only comments on your earlier work, such as praise, thanks, a problem with a drawing "
	'or a summary, or "this is only feedback, no changes please", is FEEDBACK, never IRRELEVANT, even when it is '
	"long and names problems. When it also asks for a change, classify the change.\n" + CLASSIFIER_ANCHOR
)
CLASSIFIER_EDITS = (
	(CLASSIFIER_ANCHOR, CLASSIFIER_NEW),
	('|INCOMPLETE|IRRELEVANT"', '|INCOMPLETE|FEEDBACK|IRRELEVANT"'),
)
SYSTEM_EDITS = (
	(
		"confirm, generate_process, modify_process).",
		"confirm, generate_process, modify_process, or finalize when the reply is already written, as for feedback).",
	),
)

CASE = {
	"title": "Feedback on earlier work is acknowledged, not redirected",
	"input_user_prompt": (
		"No changes please, this is only feedback: the last drawing had 10 crossing lines and the new HR tasks "
		"have no assignment mode or action."
	),
	"regex": "(?i)thank",
}


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().split("\n\n\n", 1)[1]
	anchor = "def _squash("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Stage Replies",
		"script",
		((anchor, functions + "\n\n" + anchor),),
		"def feedback_output(",
	)
	apply_edits("Server Script", TOOL, "script", TOOL_EDITS, "feedback_output(")
	edit_prompt(agent, "intent_classifier", CLASSIFIER_EDITS, "is FEEDBACK, never IRRELEVANT")
	_route_finalize(agent)
	add_eval_case(CASE)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _route_finalize(agent: str) -> None:
	prompt = frappe.db.get_value("AI Agent Configuration", agent, "system_prompt") or ""
	edited = with_edits(prompt, SYSTEM_EDITS)
	if "as for feedback" not in prompt and edited is not None:
		frappe.db.set_value("AI Agent Configuration", agent, "system_prompt", edited)
