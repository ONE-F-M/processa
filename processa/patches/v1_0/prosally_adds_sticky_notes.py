# Copyright (c) 2026, one-fm and contributors
"""ProsAlly adds a sticky note as a comment on the map, not as a step."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_notes.py"
MAP_LIB = "ProsAlly: Lib Map XML"
GENERATE = "ProsAlly \u2013 Tool Generate Process v2"
MODIFY = "ProsAlly \u2013 Tool Modify Process v2"

MODIFY_EDITS = (
	(
		"_applied_ops = []\n_ops_base = None\n",
		"_applied_ops = []\n_note_ops = []\n_ops_base = None\n",
	),
	(
		"    if _label_xml is not None:\n        _applied_ops = list(_label_ops)\n",
		'    _note_ops = [o for o in _ops_reply.get("operations") or [] if isinstance(o, dict) and o.get("op") == "add_note"]\n'
		"    if _note_ops:\n"
		'        _ops_reply["operations"] = [o for o in _ops_reply["operations"] if o not in _note_ops]\n'
		'        if not _ops_reply["operations"]:\n'
		"            _label_xml = current_xml\n"
		"            _held = None\n"
		"    if _label_xml is not None:\n        _applied_ops = list(_label_ops)\n",
	),
	(
		'else "I removed the label from " + str(len(_label_ops))',
		'else "Nothing else on the diagram changed." if _note_ops else "I removed the label from " + str(len(_label_ops))',
	),
	(
		"update_turn = _routed_write\n",
		"update_turn = _routed_write\n"
		"\n"
		"def _noting_write(conversation, write=update_turn, notes=_note_ops, before=current_xml, load=import_script, **kwargs):\n"
		'    done = kwargs.get("output") or {}\n'
		'    lib = load("ProsAlly: Lib Map XML")\n'
		'    for key in ("bpmn_xml", "pending_xml"):\n'
		"        if done.get(key):\n"
		"            done[key] = lib.keep_notes(before, done[key])\n"
		'    if notes and done.get("bpmn_xml"):\n'
		'        done["bpmn_xml"], said = lib.add_notes(done["bpmn_xml"], notes)\n'
		'        done["response"] = "\\n".join(said) + "\\n\\n" + done["response"]\n'
		"    return write(conversation, **kwargs)\n"
		"\n"
		"\n"
		"update_turn = _noting_write\n",
	),
)
GENERATE_EDITS = (
	(
		"turn = get_turn(context_docname)\n",
		"turn = get_turn(context_docname)\n"
		"\n"
		'def _keeping_write(conversation, write=update_turn, before=turn.get("current_xml", ""), load=import_script, **kwargs):\n'
		'    done = kwargs.get("output") or {}\n'
		'    if done.get("bpmn_xml"):\n'
		'        done["bpmn_xml"] = load("ProsAlly: Lib Map XML").keep_notes(before, done["bpmn_xml"])\n'
		"    return write(conversation, **kwargs)\n"
		"\n"
		"\n"
		"update_turn = _keeping_write\n",
	),
)
WRITER_ANCHOR = "- Use the ids exactly as they appear in the current diagram for existing elements."
WRITER_NEW = (
	'- {"op": "add_note", "on": "<id of the step it goes beside, or empty>", "text": "<the note>"}  adds a sticky '
	"note, a comment on the diagram. A sticky note or comment is never a step: write no add, arrow or gateway for it.\n"
	+ WRITER_ANCHOR
)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().split("\n\n\n", 1)[1]
	anchor = "def keep_positions("
	apply_edits(
		"Server Script", MAP_LIB, "script", ((anchor, functions + "\n\n" + anchor),), "def add_notes("
	)
	apply_edits("Server Script", MODIFY, "script", MODIFY_EDITS, "_noting_write")
	apply_edits("Server Script", GENERATE, "script", GENERATE_EDITS, "_keeping_write")
	edit_prompt(agent, "operation_writer", ((WRITER_ANCHOR, WRITER_NEW),), '"op": "add_note"')
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
