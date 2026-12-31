"""ProsAlly draws one lane per actor that has steps and no empty lane, and adds System (Automatic) only for an automated step.

Edits the Process Generator sub-prompt, the BPMN modelling skill, the IR library and the Generate Process scripts on
the site. Anything without the text to change, or already changed, is left alone.
"""

import frappe

AGENT_ID = "prosally_agent"
SUB_AGENT_ID = "process_generator"
SKILL = "bpmn-modelling-rules-and-ir-schema"
IR_LIBRARY = "ProsAlly: Lib IR"
GENERATE_PATTERN = "ProsAlly%Tool Generate Process%"

BLOCK_OLD = (
	"MANDATORY \u2014 SWIMLANES ARE ALWAYS REQUIRED. NO EXCEPTIONS:\n"
	"Every process you generate MUST include a pool divided into at least 2 lanes.\n"
	"There are NO single-lane, no-lane, or flat processes in this system.\n"
	'If you cannot identify 2 human roles, use "User" + "System (Automatic)" (see the\n'
	"bpmn-modelling-rules-and-ir-schema skill for when this applies).\n"
	'The output is REJECTED by the compiler if the "lanes" array is missing or has fewer than 2 entries.\n'
	"DO NOT output IR without lanes. DO NOT wait to be asked for lanes. ALWAYS include lanes.\n"
)
BLOCK_NEW = (
	"LANES: draw a pool with one lane per actor that has steps in it, and never a lane without a step.\n"
	"A process whose steps all belong to one human actor has one lane, and the compiler accepts it.\n"
	'Add "System (Automatic)" only when the process has an automated step (a scriptTask or serviceTask), '
	"and put those steps in it.\n"
	"When the designer named the lanes, draw exactly those lanes and no other (see the "
	"bpmn-modelling-rules-and-ir-schema skill).\n"
)
PROMPT_EDITS = (
	(BLOCK_OLD, BLOCK_NEW),
	(
		"  \u2022 Minimum-lane fallback: see the bpmn-modelling-rules-and-ir-schema skill\n",
		"  \u2022 One human and no automated step: one lane only; do not add System (Automatic)\n",
	),
	(
		"Create one lane per distinct actor (MINIMUM 2 LANES, ALWAYS):",
		"Create one lane per distinct actor that has steps (one lane when one actor does every step):",
	),
	(
		" If they named none, 2+ entries as usual",
		" If they named none, one lane per actor that has steps, and none without a step",
	),
	(" This overrides the two-lane minimum.", ""),
)

SKILL_OLD = (
	'if only one human is mentioned add "System (Automatic)" as a second lane so there are always at least two.'
)
SKILL_NEW = (
	"draw one lane per actor that has steps in it. One human and no automated step means one lane; "
	'add "System (Automatic)" only for an automated step.'
)

DEFAULT_LANES_OLD = '''def ensure_default_lanes(ir: dict) -> bool:
	"""Apply the generator prompt's own "User" + "System (Automatic)" lane
	fallback in code, so a missing lane structure skips a repair-pass retry.

	Mutates ``ir`` in place; returns True when it changed anything. Returns
	False when there are no nodes to assign, so the caller still re-prompts.
	"""
	import re

	if len(ir.get("lanes") or []) >= 2:
		return False
	nodes = ir.get("nodes") or []
	if not nodes:
		return False
	ir["lanes"] = [
		{"id": "user", "name": "User"},
		{"id": "system", "name": "System (Automatic)"},
	]
	for node in nodes:
		if not node.get("lane"):
			node["lane"] = "system" if node.get("type") in _system_lane_node_types() else "user"
	return True
'''
DEFAULT_LANES_NEW = '''def ensure_default_lanes(ir: dict) -> bool:
	"""Give an IR with no lanes a User lane, and System (Automatic) only when it has an automated step.

	Mutates ``ir`` in place; returns True when it changed anything. Returns False when lanes exist
	or there are no nodes to assign, so the caller still re-prompts for the latter.
	"""
	nodes = ir.get("nodes") or []
	if not nodes or ir.get("lanes"):
		return False
	automated = [node for node in nodes if node.get("type") in _system_lane_node_types()]
	ir["lanes"] = [{"id": "user", "name": "User"}]
	if automated:
		ir["lanes"].append({"id": "system", "name": "System (Automatic)"})
	for node in nodes:
		if not node.get("lane"):
			node["lane"] = "system" if automated and node in automated else "user"
	return True


def drop_empty_lanes(ir: dict) -> list[str]:
	"""Remove, in place, each lane no node is in and return the names removed; keeps at least one lane."""
	lanes = ir.get("lanes") or []
	used = {node.get("lane") for node in ir.get("nodes") or []}
	kept = [lane for lane in lanes if lane.get("id") in used]
	if not kept:
		return []
	ir["lanes"] = kept
	return [lane.get("name") or lane.get("id") for lane in lanes if lane.get("id") not in used]
'''

LANE_CHECK_OLD = (
	'    if not (_one_lane and len(ir_dict.get("lanes") or []) == 1) '
	"and not _ir_lib.ensure_default_lanes(ir_dict):\n"
)
LANE_CHECK_NEW = (
	"    for _gone in _ir_lib.drop_empty_lanes(ir_dict):\n"
	'        auto_fixes.append("Removed the lane " + str(_gone) + ": no step is in it")\n' + LANE_CHECK_OLD
)
LANE_COUNT_OLD = "        if len(_lanes) < 2:\n"
LANE_COUNT_NEW = "        if len(_lanes) < 1:\n"
LANE_PROBLEM_OLD = '"IR missing required swimlane lanes array (< 2 lanes)"'
LANE_PROBLEM_NEW = '"IR has no lanes array"'


def execute():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if name:
		_patch_prompt(name)
	_patch_skill()
	text = frappe.db.get_value("Server Script", IR_LIBRARY, "script")
	if text is not None and patched_ir_library(text) != text:
		frappe.db.set_value("Server Script", IR_LIBRARY, "script", patched_ir_library(text))
	for script in frappe.get_all("Server Script", filters={"name": ["like", GENERATE_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", script, "script") or ""
		if patched_generate(text) != text:
			frappe.db.set_value("Server Script", script, "script", patched_generate(text))


def patched_prompt(text: str) -> str:
	"""The generator prompt without the two-lane minimum; unchanged when done or an anchor is missing."""
	if BLOCK_NEW in text or any(text.count(old) != 1 for old, _new in PROMPT_EDITS):
		return text
	for old, new in PROMPT_EDITS:
		text = text.replace(old, new, 1)
	return text


def patched_skill(text: str) -> str:
	"""The modelling skill without the rule that adds a second lane for one human; unchanged when absent."""
	return text.replace(SKILL_OLD, SKILL_NEW, 1) if text.count(SKILL_OLD) == 1 else text


def patched_ir_library(text: str) -> str:
	"""The IR library that adds System (Automatic) only for an automated step and drops empty lanes."""
	if "def drop_empty_lanes" in text or text.count(DEFAULT_LANES_OLD) != 1:
		return text
	return text.replace(DEFAULT_LANES_OLD, DEFAULT_LANES_NEW, 1)


def patched_generate(text: str) -> str:
	"""The Generate Process script that accepts one lane and drops empty lanes; unchanged when done."""
	anchors = (LANE_CHECK_OLD, LANE_COUNT_OLD, LANE_PROBLEM_OLD)
	if "drop_empty_lanes" in text or any(text.count(anchor) != 1 for anchor in anchors):
		return text
	text = text.replace(LANE_CHECK_OLD, LANE_CHECK_NEW, 1).replace(LANE_COUNT_OLD, LANE_COUNT_NEW, 1)
	return text.replace(LANE_PROBLEM_OLD, LANE_PROBLEM_NEW, 1)


def _patch_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id == SUB_AGENT_ID and patched_prompt(row.prompt_text or "") != row.prompt_text:
			row.prompt_text = patched_prompt(row.prompt_text)
			doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
			frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _patch_skill() -> None:
	body = frappe.db.get_value("AI Skill", SKILL, "body")
	if body is not None and patched_skill(body) != body:
		frappe.db.set_value("AI Skill", SKILL, "body", patched_skill(body))
		frappe.clear_cache()
