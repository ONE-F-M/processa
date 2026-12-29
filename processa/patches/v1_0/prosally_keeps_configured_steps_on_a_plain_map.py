# Copyright (c) 2026, one-fm and contributors
"""ProsAlly keeps the type and settings of configured steps when it edits a non-executable map.

It also offers no step settings with a request that only makes the map executable, and its eval case reads the reply.
"""

import frappe

from processa.patches.v1_0.prosally_makes_a_map_executable_in_place import CASE_TITLE
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

LAYOUT_EDITS = (
	(
		'\t\tif node.get("type") in _none_task_sources():\n\t\t\tnode["type"] = "task"\n',
		'\t\tkept = node.pop("keep_type", False)\n'
		'\t\tif node.get("type") in _none_task_sources() and not kept:\n\t\t\tnode["type"] = "task"\n',
	),
)
MAP_EDITS = (
	(
		"def keep_process_kind(",
		"def _mark_kept_types(nodes: list, current: dict, typed: tuple) -> None:\n"
		'\t"""Mark each task that already has its type on the open map, at any depth."""\n'
		"\tfor node in nodes or []:\n"
		'\t\tif node.get("type") in typed and current.get(node.get("id")) == node.get("type"):\n'
		'\t\t\tnode["keep_type"] = True\n'
		'\t\t_mark_kept_types((node.get("children") or {}).get("nodes"), current, typed)\n\n\n'
		"def keep_process_kind(",
	),
	(
		'\tcurrent = {e.get("id"): e.tag.split("}")[-1] for e in root.iter() if e.get("id")}\n\treturn [\n',
		'\tcurrent = {e.get("id"): e.tag.split("}")[-1] for e in root.iter() if e.get("id")}\n'
		'\t_mark_kept_types(ir.get("nodes"), current, typed)\n\treturn [\n',
	),
)
# The map library sets the mark the layout library reads, so the layout library is edited first.
SCRIPT_EDITS = (
	("ProsAlly: Lib Layout", LAYOUT_EDITS, "keep_type"),
	("ProsAlly: Lib Map XML", MAP_EDITS, "keep_type"),
)

PROMPT_MARKER = "asks only for that, leave settings empty"
PROMPT_OLD = "executable and keep every step, arrow, lane and setting."
PROMPT_EDITS = ((PROMPT_OLD, f"{PROMPT_OLD} When the person {PROMPT_MARKER}."),)

OLD_CHECK = r'"action_intent"\s*:\s*"MODIFY_EXISTING"'
NEW_CHECK = r"(?s)^(?!.*(?:from scratch|draw only)).*keep every step, arrow, lane and setting"


def execute():
	config = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not config:
		return
	for script, edits, marker in SCRIPT_EDITS:
		apply_edits("Server Script", script, "script", edits, marker)
	edit_prompt(config, "intent_classifier", PROMPT_EDITS, PROMPT_MARKER)
	for case in frappe.get_all("AI Eval Case", filters={"title": CASE_TITLE}, pluck="name"):
		frappe.db.set_value("AI Eval Assertion", {"parent": case, "value": OLD_CHECK}, "value", NEW_CHECK)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
