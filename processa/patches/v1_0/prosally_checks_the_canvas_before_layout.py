# Copyright (c) 2026, one-fm and contributors
"""ProsAlly checks the diagram before it calls a request a re-layout."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_canvas.py"
CLASSIFY = "ProsAlly \u2013 Tool Classify Intent v2"

CLASSIFY_EDITS = (
	(
		'    _parts.append("User message: " + _asked)\n',
		"    _canvas = _stage_lib.canvas_note(current_xml)\n"
		"    if _canvas:\n"
		"        _parts.append(_canvas)\n"
		'    _parts.append("User message: " + _asked)\n',
	),
	(
		"    if named_ghost and intent in _ACTION_INTENTS:\n",
		'    if named_ghost and intent in (_ACTION_INTENTS | {"RELAYOUT"}):\n',
	),
)
CLASSIFIER_ANCHOR = "the layout part is applied after the change."
CLASSIFIER_NEW = (
	CLASSIFIER_ANCHOR
	+ " RELAYOUT only moves what is already on the diagram. When the request names a step, branch, lane or decision "
	"that is not in the list of what is named on the diagram, classify as MODIFY_EXISTING, never RELAYOUT, and say "
	"plainly in intro that it is not on the diagram and will be added back. A RELAYOUT confirmation lists only what "
	"is on the diagram."
)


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
		"def canvas_note(",
	)
	apply_edits("Server Script", CLASSIFY, "script", CLASSIFY_EDITS, "canvas_note(")
	edit_prompt(
		agent, "intent_classifier", ((CLASSIFIER_ANCHOR, CLASSIFIER_NEW),), "only moves what is already"
	)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
