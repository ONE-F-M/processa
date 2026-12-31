# Copyright (c) 2026, one-fm and contributors
"""ProsAlly asks whether a new process is executable until the person has said."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_confirms_executable_or_not import add_eval_case
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_kind.py"
CONTEXT = "ProsAlly \u2013 Build Context v2"
CLASSIFY = "ProsAlly \u2013 Tool Classify Intent v2"

CLASSIFY_EDITS = (
	(
		'    if no_draw and intent in (_ACTION_INTENTS | {"RELAYOUT", "TASKS_TO_NONE"}):\n',
		# The model reads attached files, which this check cannot.
		'    if intent in _GENERATE_INTENTS and not turn.get("files") and not _stage_lib.kind_stated([message, *_scope_texts]):\n'
		'        intent = "INCOMPLETE"\n'
		'        reason = "needs the kind of process, executable or non-executable"\n'
		'    if no_draw and intent in (_ACTION_INTENTS | {"RELAYOUT", "TASKS_TO_NONE"}):\n',
	),
)
CONTEXT_EDITS = (
	(
		'elif _brief.is_long(_steps, _lanes) and not _brief.has_drawing(task_data.get("current_xml", "") or ""):',
		'elif _brief.is_long(_steps, _lanes) and not _brief.has_drawing(task_data.get("current_xml", "") or "") '
		'and _stage_lib.kind_stated([_text, *frappe.get_all("Chat Message", filters={"conversation": conversation_id, "message_type": "User"}, pluck="text")]):',
	),
)
CLASSIFIER_ANCHOR = '- For GENERATE_NEW and OVERWRITE_EXISTING, say in "intro" which kind the person chose.'
CLASSIFIER_NEW = (
	"- CRITICAL: There is no default kind of process. Notes from earlier work never choose it, and reason never "
	"speaks of a default or an earlier agreement.\n" + CLASSIFIER_ANCHOR
)

CASE = {
	"title": "A long new-process brief with no stated kind gets the executable question",
	"input_user_prompt": (
		"Draw the Leave Encashment process. The employee submits a request, the system checks the leave balance "
		"and assigns it to the HR Officer, the HR Officer reviews it, the Finance Manager approves it, the system "
		"updates the employee record, creates the payment entry and emails the employee."
	),
	"regex": '(?i)"intent"\\s*:\\s*"INCOMPLETE"',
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
		"def kind_stated(",
	)
	apply_edits("Server Script", CLASSIFY, "script", CLASSIFY_EDITS, "kind_stated(")
	apply_edits("Server Script", CONTEXT, "script", CONTEXT_EDITS, "kind_stated(")
	edit_prompt(
		agent, "intent_classifier", ((CLASSIFIER_ANCHOR, CLASSIFIER_NEW),), "no default kind of process"
	)
	add_eval_case(CASE)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
