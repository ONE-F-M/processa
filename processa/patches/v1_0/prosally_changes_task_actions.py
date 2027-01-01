# Copyright (c) 2026, one-fm and contributors
"""ProsAlly can change a user task's action buttons, so gateway conditions and buttons stay in step."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits, with_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_task_actions.py"
MAP_ANCHOR = "def apply_documentation("

IR_HANDLER = """def _set_actions(ir: dict, operation: dict) -> str:
	node = _by_id(ir["nodes"], operation.get("id"))
	if not node or node.get("type") != "userTask":
		return frappe._("only a user task has action buttons")
	if not [a for a in operation.get("actions") or [] if str(a).strip()]:
		return frappe._("no action names were given")
	return ""


"""

IR_EDITS = (
	(
		'"set_documentation": _set_documentation,',
		'"set_documentation": _set_documentation,\n\t\t"set_actions": _set_actions,',
	),
	("def _set_documentation(", IR_HANDLER + "def _set_documentation("),
)

REPLY_EDITS = (
	(
		'\t\tif op == "add" and kind == "sequenceFlow":\n',
		'\t\tif op == "set_actions":\n'
		'\t\t\tactions = ", ".join(quoted(a) for a in operation.get("actions") or [])\n'
		'\t\t\tlines.append(frappe._("Changed the actions of {0} to {1}.").format(label(target), actions))\n'
		'\t\telif op == "add" and kind == "sequenceFlow":\n',
	),
)

TOOL_EDITS = (
	(
		'    _ops_parts.append("Current diagram as IR JSON:\\n" + json.dumps(_ops_base))\n',
		'    _ops_parts.append("Current diagram as IR JSON:\\n" + json.dumps(_ops_base))\n'
		"    _ops_parts.append(_xml_lib.task_actions_note(current_xml))\n",
	),
	(
		'                if _op.get("op") == "set_documentation":\n',
		'                if _op.get("op") == "set_actions":\n'
		'                    for _n in _seen.get("nodes") or []:\n'
		'                        if _n.get("id") == _op.get("id"):\n'
		'                            _n["actions"] = _op.get("actions")\n'
		'                if _op.get("op") == "set_documentation":\n',
	),
)

PROMPT_EDITS = (
	(
		"\nHow removing works:",
		'- {"op": "set_actions", "id": "<id of a user task>", "actions": ["<name>"]}  sets all of the task\'s action '
		"buttons, in order. This is not a step setting to skip. When a gateway after the task tests the action, "
		"also set_condition on its arrows with the same names.\n\nHow removing works:",
	),
)


def map_edits() -> tuple:
	functions = (DATA / FUNCTIONS).read_text()
	return (
		(MAP_ANCHOR, functions + "\n\n" + MAP_ANCHOR),
		(
			'\tdocs = [o for o in operations if o.get("op") == "set_documentation"]\n',
			"\txml = apply_task_actions(xml, operations)\n"
			'\tdocs = [o for o in operations if o.get("op") == "set_documentation"]\n',
		),
	)


def execute():
	name = frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID})
	if not name:
		return
	# The writer is added before the prompt starts offering the operation.
	apply_edits("Server Script", "ProsAlly: Lib Map XML", "script", map_edits(), "def apply_task_actions(")
	apply_edits("Server Script", "ProsAlly: Lib IR", "script", IR_EDITS, "def _set_actions(")
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", REPLY_EDITS, 'op == "set_actions"')
	apply_edits(
		"Server Script", "ProsAlly \u2013 Tool Modify Process v2", "script", TOOL_EDITS, '"set_actions"'
	)
	_edit_prompt(name)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _edit_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id != "operation_writer" or '"set_actions"' in (row.prompt_text or ""):
			continue
		edited = with_edits(row.prompt_text or "", PROMPT_EDITS)
		if edited is None:
			frappe.log_error(
				title="prosally_changes_task_actions: anchor not found",
				message="operation_writer prompt is left as it is.",
			)
			continue
		row.prompt_text = edited
		doc.save(ignore_permissions=True)  # a patch runs as Administrator with no request user to check
