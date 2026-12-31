# Copyright (c) 2026, one-fm and contributors
"""ProsAlly answers a request for ideas with concrete steps, owners and changes, using company documents."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt, with_edits

FUNCTIONS = "prosally_advice.py"
TOOL = "ProsAlly \u2013 Tool Classify Intent v2"

TOOL_EDITS = (
	(
		r'_hist + "\n\nQuestion: " + message)',
		r'_hist + "\n\nQuestion: " + message + _ctx_lib.advice_context(context_docname, message, process_name, current_xml, instance=instance))',
	),
)
EXPLAINER_EDITS = (
	(
		"Never draw, propose or make a change.",
		"Never draw or make a change. Propose changes only when the person asks for ideas, following the rules given with the question.",
	),
)
CLASSIFIER_ANCHOR = "- CRITICAL: When the person asks what changes you made, classify as EXPLAIN"
CLASSIFIER_NEW = (
	"- CRITICAL: A question that only asks for ideas or suggestions about the process, such as suggest three ways "
	"to simplify it, is EXPLAIN.\n" + CLASSIFIER_ANCHOR
)
SYSTEM_ANCHOR = (
	"- When classify_intent's `next` is generate_process or modify_process, call `search_dms_documents`"
)
SYSTEM_NEW = (
	"- On an EXPLAIN turn classify_intent has already written the reply and returns next finalize: call no other "
	"tool. It searches the company documents itself when ideas are asked for. The reply is plain words, names the "
	"steps and who does them, and changes nothing.\n" + SYSTEM_ANCHOR
)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().split("\n\n\n", 1)[1]
	anchor = "def search_dms_for_turn("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Context",
		"script",
		((anchor, functions + "\n\n" + anchor),),
		"def advice_context(",
	)
	apply_edits("Server Script", TOOL, "script", TOOL_EDITS, "advice_context(")
	edit_prompt(agent, "explainer", EXPLAINER_EDITS, "Propose changes only when")
	edit_prompt(agent, "intent_classifier", ((CLASSIFIER_ANCHOR, CLASSIFIER_NEW),), "only asks for ideas")
	_describe_explain_turn(agent)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _describe_explain_turn(agent: str) -> None:
	prompt = frappe.db.get_value("AI Agent Configuration", agent, "system_prompt") or ""
	edited = with_edits(prompt, ((SYSTEM_ANCHOR, SYSTEM_NEW),))
	if "On an EXPLAIN turn" not in prompt and edited is not None:
		frappe.db.set_value("AI Agent Configuration", agent, "system_prompt", edited)
