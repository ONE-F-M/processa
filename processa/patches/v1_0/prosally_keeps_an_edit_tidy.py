# Copyright (c) 2026, one-fm and contributors
"""ProsAlly gives added steps their own row and says when an edit leaves more crossing lines."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_own_row.py"
WARNING = "prosally_crossing_warning.py"
MAP_LIB = "ProsAlly: Lib Map XML"
LAYOUT_LIB = "ProsAlly: Lib Layout"
MODIFY = "ProsAlly \u2013 Tool Modify Process v2"

ROW_EDITS = (
	(
		'\tplaced = {key: box for key, box in old["shapes"].items() if key not in moved}\n',
		"\trow = _own_row(moved, new, old)\n"
		"\tif row:\n"
		"\t\told = row[0]\n"
		'\tplaced = {key: box for key, box in old["shapes"].items() if key not in moved}\n',
	),
	(
		"\tif not _place_steps(moved, placed, new, old, lines, labels, borders):\n",
		"\tif row:\n"
		"\t\tplaced.update(row[1])\n"
		"\telif not _place_steps(moved, placed, new, old, lines, labels, borders):\n",
	),
)
MODIFY_EDITS = (
	(
		"            if _relaid:\n",
		"            if _relaid and not _layout_lib.crossing_warning(merged_xml, _relaid):\n",
	),
	(
		"update_turn = _routed_write\n",
		"update_turn = _routed_write\n"
		"\n"
		"def _tidy_write(conversation, write=update_turn, before=current_xml, load=import_script, outcome=result, **kwargs):\n"
		'    done = kwargs.get("output") or {}\n'
		'    warning = load("ProsAlly: Lib Layout").crossing_warning(before, done["bpmn_xml"]) if done.get("bpmn_xml") else ""\n'
		"    if warning:\n"
		'        done["response"] = warning + "\\n\\n" + done["response"]\n'
		'        outcome["open_problems"] = (outcome.get("open_problems") or []) + [warning]\n'
		"    return write(conversation, **kwargs)\n"
		"\n"
		"\n"
		"update_turn = _tidy_write\n",
	),
)


def execute():
	if not frappe.db.exists("Server Script", MAP_LIB):
		return
	_add_functions(MAP_LIB, FUNCTIONS, "def keep_positions(", "def _own_row(")
	_add_functions(LAYOUT_LIB, WARNING, "def audit_layout(", "def crossing_warning(")
	apply_edits("Server Script", MAP_LIB, "script", ROW_EDITS, "row = _own_row(")
	apply_edits("Server Script", MODIFY, "script", MODIFY_EDITS, "_tidy_write")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _add_functions(script: str, data_file: str, anchor: str, marker: str) -> None:
	functions = (DATA / data_file).read_text().split("\n\n\n", 1)[1]
	apply_edits("Server Script", script, "script", ((anchor, functions + "\n\n" + anchor),), marker)
