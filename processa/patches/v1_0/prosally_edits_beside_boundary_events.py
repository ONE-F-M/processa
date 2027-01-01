# Copyright (c) 2026, one-fm and contributors
"""ProsAlly writes a targeted edit straight into a map that holds boundary events or data stores."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_edit_in_place.py"
MAP_ANCHOR = "def keep_process_kind("

TOOL_EDITS = (
	("_ops_base = None\n_label_xml = None\n", "_ops_base = None\n_held = None\n_label_xml = None\n"),
	(
		"    _ops_base = _xml_lib.xml_to_ir(current_xml)\n",
		"    _ops_base = _xml_lib.xml_to_ir(current_xml)\n"
		"    if _ops_base is None:\n"
		"        _held = _ops_base = _xml_lib.ir_beside_fixed_elements(current_xml)\n",
	),
	(
		"if _ops_failed:\n    _ops_ir = None\n",
		"# A map with boundary events or data stores is edited where it is, never drawn again.\n"
		"if _held and _label_xml is None and not (_ops_failed or _ops_declined or _redraw_asked):\n"
		"    if _ops_ir is None:\n"
		'        _ops_failed = "That needs the map drawn again, which would lose its boundary events or data stores."\n'
		"    else:\n"
		"        _label_xml, _ops_failed = _xml_lib.write_edit(current_xml, _held, _ops_ir)\n"
		"        if _label_xml:\n"
		"            _label_xml = _xml_lib.apply_documentation(_label_xml, _applied_ops)\n"
		"if _ops_failed:\n    _ops_ir = None\n",
	),
	(
		'"response": "I made the process executable',
		'"response": ("I\'ve updated the process, changing only what you asked for."'
		" + _replies.describe_changes(current_xml, _label_xml, _applied_ops) + _replies.not_done_note(_skipped))"
		' if _held else "I made the process executable',
	),
	(
		"if _label_xml is not None:\n    output = {\n",
		"# An in-place edit that drops a configured step asks first, like a redrawn one.\n"
		"_held_removed = _xml_lib.transfer_properties(current_xml, _label_xml)[1] if _held and _label_xml else []\n"
		"if _held_removed:\n"
		"    output = {\n"
		'        "intent": "CONFIRM_REMOVAL",\n'
		'        "action_intent": "MODIFY_EXISTING",\n'
		'        "response": _replies.format_removal_warning(_held_removed),\n'
		'        "options": ["Yes, apply changes", "No, keep existing"],\n'
		'        "pending_xml": _xml_lib.put_back_libraries(_label_xml, _libraries),\n'
		"    }\n"
		"    update_turn(context_docname, output=output, done=True)\n"
		'    result["modified"] = False\n'
		'    result["needs_removal_confirm"] = True\n'
		"elif _label_xml is not None:\n    output = {\n",
	),
)


def map_edits() -> tuple:
	return ((MAP_ANCHOR, (DATA / FUNCTIONS).read_text() + "\n\n" + MAP_ANCHOR),)


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	# The tool calls the library functions, so the library is edited first.
	apply_edits("Server Script", "ProsAlly: Lib Map XML", "script", map_edits(), "def write_edit(")
	apply_edits(
		"Server Script", "ProsAlly \u2013 Tool Modify Process v2", "script", TOOL_EDITS, "_held = None"
	)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
