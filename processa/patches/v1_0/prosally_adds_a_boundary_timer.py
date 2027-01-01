# Copyright (c) 2026, one-fm and contributors
"""ProsAlly adds a timer on a step where the map is, without drawing the map again."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits, with_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_boundary_timer.py"
MAP_ANCHOR = "def write_edit("

IR_HANDLER = """def _add_timer(ir: dict, operation: dict) -> str:
	import re

	new_id, host = operation.get("id"), _by_id(ir["nodes"], operation.get("on"))
	duration = str(operation.get("duration") or "").strip().upper()
	if not new_id or _element(ir, new_id):
		return frappe._("it clashes with something already on the diagram")
	if not host or not (host["type"].lower().endswith("task") or host["type"] == "subProcess"):
		return frappe._("a timer can only be attached to a step on the diagram")
	if not re.fullmatch(r"P(?=\\w)(\\d+[YMWD])*(T(\\d+[HMS])+)?", duration):
		return frappe._("the timer needs a duration, such as P30D")
	ir["nodes"].append(
		{
			"id": new_id,
			"type": "boundaryEvent",
			"name": operation.get("name") or "",
			"on": host["id"],
			"duration": duration,
			"interrupting": operation.get("interrupting") is not False,
		}
	)
	return ""


"""

IR_EDITS = (
	(
		'"set_documentation": _set_documentation,',
		'"set_documentation": _set_documentation,\n\t\t"add_timer": _add_timer,',
	),
	("def _set_documentation(", IR_HANDLER + "def _set_documentation("),
)

REPLY_EDITS = (
	(
		'\t\tkind = operation.get("type")\n',
		'\t\tkind = operation.get("type")\n'
		'\t\tif op == "add_timer":\n'
		'\t\t\tknown[target] = ("boundaryEvent", operation.get("name") or "")\n'
		'\t\t\tlines.append(frappe._("Added a timer to {0}.").format(label(operation.get("on"))))\n'
		"\t\t\tcontinue\n",
	),
)

TOOL_EDITS = (
	(
		"if _held and _label_xml is None and not (",
		"# Only the in-place writer can draw a timer event.\n"
		'if _ops_ir is not None and any(_op.get("op") == "add_timer" for _op in _applied_ops):\n'
		"    _held = _held or _ops_base\n"
		"if _held and _label_xml is None and not (",
	),
)

PROMPT_EDITS = (
	(
		"\nHow removing works:",
		'- {"op": "add_timer", "id": "<new id>", "on": "<id of a task>", "duration": "<ISO 8601, such as P30D>", '
		'"name": "<name>", "interrupting": true}  attaches a new timer to a task. Then add the steps it leads to, '
		"and an arrow from the timer id. This is not a step setting to skip.\n\nHow removing works:",
	),
)


def map_edits() -> tuple:
	return (
		(MAP_ANCHOR, (DATA / FUNCTIONS).read_text() + "\n\n" + MAP_ANCHOR),
		(
			'{"id": node_id})\n',
			'{"id": node_id})\n\t\t\tif node["type"] == "boundaryEvent":\n\t\t\t\t_set_timer(element, node)\n',
		),
		# A timer is the one new event with nothing leading into it.
		('n["type"] != "startEvent" and', 'n["type"] not in ("startEvent", "boundaryEvent") and'),
		(
			"\t_draw(root, added, new_flows, moved)\n",
			"\tproblem = _timer_problem(root, added)\n"
			"\tif problem:\n"
			"\t\treturn None, problem\n"
			"\t_draw(root, added, new_flows, moved)\n",
		),
		(
			"\tpending = list(added)\n",
			'\tpending = sorted(added, key=lambda n: n["type"] != "boundaryEvent")\n'
			'\ttimers = {n["id"] for n in added if n["type"] == "boundaryEvent"}\n',
		),
		(
			"\t\tpending.remove(node)\n",
			"\t\tpending.remove(node)\n"
			'\t\tsource = next((s for s, t in links if t == node["id"]), None)\n'
			'\t\tif node["id"] in timers or source in timers:\n'
			"\t\t\t_draw_branch(plane, shapes, box, node, source)\n"
			"\t\t\tcontinue\n",
		),
	)


def execute():
	name = frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID})
	if not name:
		return
	# The writer is edited before the prompt starts offering the operation.
	apply_edits("Server Script", "ProsAlly: Lib Map XML", "script", map_edits(), "def _set_timer(")
	apply_edits("Server Script", "ProsAlly: Lib IR", "script", IR_EDITS, "def _add_timer(")
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", REPLY_EDITS, 'op == "add_timer"')
	apply_edits(
		"Server Script", "ProsAlly \u2013 Tool Modify Process v2", "script", TOOL_EDITS, '"add_timer"'
	)
	_edit_prompt(name)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _edit_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id != "operation_writer" or '"add_timer"' in (row.prompt_text or ""):
			continue
		edited = with_edits(row.prompt_text or "", PROMPT_EDITS)
		if edited is None:
			frappe.log_error(
				title="prosally_adds_a_boundary_timer: anchor not found",
				message="operation_writer prompt is left as it is.",
			)
			continue
		row.prompt_text = edited
		doc.save(ignore_permissions=True)  # a patch runs as Administrator with no request user to check
