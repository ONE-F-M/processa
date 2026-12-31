# Copyright (c) 2026, one-fm and contributors
"""ProsAlly matches a change to the step it names, or says in plain words which one it could not find."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_refs.py"
IR_LIB = "ProsAlly: Lib IR"

APPLY_EDITS = (
	(
		"\t\ttrial = copy.deepcopy(edited)\n",
		"\t\tunknown = _resolve_refs(edited, operation)\n"
		"\t\tif unknown:\n"
		"\t\t\tskipped.append(unknown)\n"
		"\t\t\tcontinue\n"
		"\t\ttrial = copy.deepcopy(edited)\n",
	),
)
WRITER_ANCHOR = "- Use the ids exactly as they appear in the current diagram for existing elements."
WRITER_NEW = (
	"- To remove a step, write one remove with that step's own id. The steps beside it are joined for you, so never "
	"remove, add or make up an arrow to close the gap.\n" + WRITER_ANCHOR
)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().split("\n\n\n", 1)[1]
	anchor = "def apply_operations_partial("
	apply_edits(
		"Server Script", IR_LIB, "script", ((anchor, functions + "\n\n" + anchor),), "def _resolve_refs("
	)
	apply_edits("Server Script", IR_LIB, "script", APPLY_EDITS, "unknown = _resolve_refs(")
	edit_prompt(agent, "operation_writer", ((WRITER_ANCHOR, WRITER_NEW),), "to close the gap")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
