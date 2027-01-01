# Copyright (c) 2026, one-fm and contributors
"""ProsAlly reports what an edit removed, kept and could not do, and holds back unasked parallel steps."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_reply_honesty.py"

ELEMENT_WORDS = (
	"def _element_words():\n\treturn {\n",
	'def _element_words():\n\treturn {\n\t\t"textAnnotation": "the note",\n\t\t"association": "the link",\n'
	'\t\t"dataStoreReference": "the data store",\n\t\t"lane": "the lane",\n',
)

NAME_EDITS = (
	("\t\treturn _element_label(kind, name)\n", "\t\treturn _element_label(kind, name or element_id)\n"),
	(
		"_element_label(kind, name), _element_words().get(",
		"_element_label(kind, name or elem_id), _element_words().get(",
	),
	(
		'lines.append(frappe._("Removed {0}.").format(_element_label(kind, name)))',
		'lines.append(frappe._("Removed {0}.").format(_element_label(kind, name or elem_id)))',
	),
)

_FIXED = '" All existing configurations have been preserved. Review the changes on the canvas.") + '
_CHECKED = '" " + _replies.kept_note(current_xml, merged_xml) + " Review the changes on the canvas.") + '
_UNASKED = (
	"    for _p in _replies.unrequested_changes(current_xml, merged_xml, _layout_text, _constraints):\n"
)
_DESCRIBE = "        _changes = _replies.describe_changes(current_xml, merged_xml, _applied_ops if _ops_ir is not None else None)\n"
_REPLIED = (
	'        update_turn(context_docname, output=output, done=True)\n        result["modified"] = _changed\n'
)
_IN_PLACE = (
	"_replies.describe_changes(current_xml, _label_xml, _applied_ops) + _replies.not_done_note(_skipped))"
)
_IN_PLACE_CHECKED = (
	'"\\n\\n" + _replies.kept_note(current_xml, _label_xml)'
	" + _replies.explain_changes(_replies.describe_changes(current_xml, _label_xml, _applied_ops), current_xml, _layout_text)"
	" + _replies.not_done_note(_skipped) + _replies.limit_note(_layout_text))"
)
_IN_PLACE_END = '"bpmn_xml": _xml_lib.put_back_libraries(_label_xml, _libraries),\n    }\n'
_HOLD_BESIDE = """    _beside = _replies.parallel_beside(current_xml, _label_xml, _layout_text)
    if _beside:
        _asked = frappe._("Tell me which existing step to change, or say you want the new steps side by side.")
        _held_reply = frappe._("I did not apply this change:") + "\\n- " + "\\n- ".join(_beside) + "\\n\\n" + _asked
        output = {"intent": "CLARIFY", "action_intent": "MODIFY_EXISTING", "response": _held_reply, "scope_id": "", "options": []}
"""
_IN_PLACE_SAVED = (
	'    update_turn(context_docname, output=output, done=True)\n    result["modified"] = True\n'
)
_IN_PLACE_RECORD = 'json.dumps({"bpmn_xml": output["bpmn_xml"]}'
TOOL_EDITS = (
	(_IN_PLACE_SAVED, _IN_PLACE_SAVED.replace("= True", '= "bpmn_xml" in output')),
	(_IN_PLACE_RECORD, 'json.dumps({"bpmn_xml": output.get("bpmn_xml")}'),
	(_IN_PLACE_END, _IN_PLACE_END + _HOLD_BESIDE),
	(_IN_PLACE, _IN_PLACE_CHECKED),
	*((_FIXED + tail, _CHECKED + tail) for tail in ("_changes", "_links", "_refs")),
	(
		_UNASKED,
		"    _new_problems.extend(_replies.parallel_beside(current_xml, merged_xml, _layout_text))\n"
		+ _UNASKED,
	),
	(
		_DESCRIBE,
		_DESCRIBE + "        _changes = _replies.explain_changes(_changes, current_xml, _layout_text)\n",
	),
	(_REPLIED, '        output["response"] += _replies.limit_note(_layout_text)\n' + _REPLIED),
)


def reply_edits() -> tuple:
	return (
		("def _element_label(", (DATA / FUNCTIONS).read_text().lstrip() + "def _element_label("),
		ELEMENT_WORDS,
		*NAME_EDITS,
	)


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	# The tool calls the new functions, so the library is edited first.
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", reply_edits(), "def kept_note(")
	apply_edits(
		"Server Script", "ProsAlly \u2013 Tool Modify Process v2", "script", TOOL_EDITS, "_replies.kept_note("
	)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
