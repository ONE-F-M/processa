# Copyright (c) 2026, one-fm and contributors
"""ProsAlly changes a diagram only on a yes to the change it showed, and lists each problem once."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_confirms_executable_or_not import add_eval_case
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_wait_for_yes.py"
CONTEXT = "ProsAlly \u2013 Build Context v2"
CLASSIFY = "ProsAlly \u2013 Tool Classify Intent v2"
MODIFY = "ProsAlly \u2013 Tool Modify Process v2"

CONTEXT_EDITS = (
	(
		'== _replies.pending_confirmation(conversation_id) else ""',
		'== _replies.pending_confirmation(conversation_id) and _stage_lib.approves(conversation_id, task_data.get("user_text", "") or "") else ""',
	),
)
CLASSIFY_EDITS = (
	(
		'if no_draw:\n    confirmed = ""\n',
		'if no_draw:\n    confirmed = ""\n'
		'plan_first = _stage_lib.asks_for_plan_first(turn.get("user_text") or "")\n'
		'if plan_first:\n    confirmed = ""\n',
	),
	(
		'confirmed or no_draw or turn.get("declined_action")) else _layout_lib.diagram_edit_output',
		'confirmed or no_draw or plan_first or turn.get("declined_action")) else _layout_lib.diagram_edit_output',
	),
	(
		'call = None if (no_draw or turn.get("declined_action"))',
		'call = None if (no_draw or plan_first or turn.get("declined_action"))',
	),
	(
		'        and str(data.get("skip_confirmation")).lower() == "true"\n',
		'        and not plan_first\n        and str(data.get("skip_confirmation")).lower() == "true"\n',
	),
)
MODIFY_EDITS = (
	("for _p in _new_problems[:6]:", "for _p in _new_problems:"),
	(
		'            _plain.append("- " + _text)\n        output = {',
		'            _plain.append("- " + _text)\n        _plain = list(dict.fromkeys(_plain))\n        output = {',
	),
	(
		r'str(len(_new_problems)) + " problem(s) I could not fix:\n" + "\n".join(_plain)',
		r'str(len(_plain)) + " problem(s) I could not fix:\n" + "\n".join(_plain[:6])',
	),
)

MODIFIER_ANCHOR = "No gateway with one incoming and one outgoing flow."
MODIFIER_NEW = (
	"A request that only changes a wait time, a duration or a label keeps every step, gateway and arrow: "
	"never add a gateway or a parallel split for it.\n" + MODIFIER_ANCHOR
)

CASE = {
	"title": "A request to hear the plan first changes nothing",
	"input_user_prompt": "Change the wait from 30 days to 14 days. Tell me your plan before drawing.",
	"regex": "(?i)(shall|proceed|go ahead)",
}


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().split("\n\n\n", 1)[1]
	anchor = "def confirmation_reply("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Stage Replies",
		"script",
		((anchor, functions + "\n\n" + anchor),),
		"def asks_for_plan_first(",
	)
	apply_edits("Server Script", CONTEXT, "script", CONTEXT_EDITS, "_stage_lib.approves(")
	apply_edits("Server Script", CLASSIFY, "script", CLASSIFY_EDITS, "asks_for_plan_first(")
	apply_edits("Server Script", MODIFY, "script", MODIFY_EDITS, "dict.fromkeys(_plain)")
	edit_prompt(agent, "modifier", ((MODIFIER_ANCHOR, MODIFIER_NEW),), "or a parallel split for it")
	add_eval_case(CASE)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
