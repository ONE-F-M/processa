# Copyright (c) 2026, one-fm and contributors
"""ProsAlly changes how long a timer on the diagram waits, where it sits."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

IR_FUNCTIONS = "prosally_set_duration_ir.py"
MAP_FUNCTIONS = "prosally_set_duration_map.py"
TOOL = "ProsAlly \u2013 Tool Modify Process v2"

IR_EDITS = (
	('"set_actions": _set_actions,\n', '"set_actions": _set_actions,\n\t\t"set_duration": _set_duration,\n'),
)
MAP_EDITS = (
	(
		"xml = apply_task_actions(xml, operations)\n",
		"xml = apply_durations(apply_task_actions(xml, operations), operations)\n",
	),
)
REPLY_EDITS = (
	(
		'elif op == "add" and kind == "sequenceFlow":\n',
		'elif op == "set_duration":\n'
		'			lines.append(frappe._("Changed the timer of {0} to {1}.").format(label(target), operation.get("duration")))\n'
		'		elif op == "add" and kind == "sequenceFlow":\n',
	),
)
TOOL_EDITS = (
	(
		"if _ops_base:\n    _ops_parts = []\n",
		"if _ops_base:\n    _ops_base = _xml_lib.with_durations(_ops_base, current_xml)\n    _ops_parts = []\n",
	),
	# Only the in-place writer keeps the rest of the timer as it is.
	('_op.get("op") == "add_timer" for _op', '_op.get("op") in ("add_timer", "set_duration") for _op'),
)

WRITER_ANCHOR = '- {"op": "add_timer",'
WRITER_NEW = (
	'- {"op": "set_duration", "id": "<id of a node that has a duration>", "duration": "<ISO 8601, such as P14D>"}  '
	"changes how long an existing timer waits. This is not a step setting to skip.\n" + WRITER_ANCHOR
)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	_add("ProsAlly: Lib IR", IR_FUNCTIONS, "def _add_timer(", "def _set_duration(")
	_add("ProsAlly: Lib Map XML", MAP_FUNCTIONS, "def apply_documentation(", "def apply_durations(")
	apply_edits("Server Script", "ProsAlly: Lib IR", "script", IR_EDITS, '"set_duration": _set_duration')
	apply_edits(
		"Server Script", "ProsAlly: Lib Map XML", "script", MAP_EDITS, "apply_durations(apply_task_actions("
	)
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", REPLY_EDITS, 'op == "set_duration"')
	apply_edits("Server Script", TOOL, "script", TOOL_EDITS, "with_durations(")
	edit_prompt(agent, "operation_writer", ((WRITER_ANCHOR, WRITER_NEW),), '"set_duration"')
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _add(script: str, data_file: str, anchor: str, marker: str) -> None:
	functions = (DATA / data_file).read_text().split("\n\n\n", 1)[1]
	apply_edits("Server Script", script, "script", ((anchor, functions + "\n\n" + anchor),), marker)
