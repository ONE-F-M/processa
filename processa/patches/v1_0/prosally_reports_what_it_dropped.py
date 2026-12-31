# Copyright (c) 2026, one-fm and contributors
"""ProsAlly names what an edit removed, and says everything was kept only when it was."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

KEPT_NOTE = '''def kept_note(previous_xml: str, xml: str) -> str:
	"""Whether the edit kept every element and setting, and if not, which it dropped."""
	from collections import Counter

	before, after = element_names(previous_xml), element_names(xml)
	removed = [
		_element_label(kind, name or elem_id)
		for elem_id, (kind, name) in before.items()
		if elem_id not in after and kind not in ("sequenceFlow", "laneSet")
	]
	paths = [Counter(n for k, n in side.values() if k == "sequenceFlow" and n) for side in (before, after)]
	removed += [_element_label("sequenceFlow", name) for name in (paths[0] - paths[1]).elements()]
	old, new = _settings(previous_xml), _settings(xml)
	lost = [
		_element_label(before[i][0], before[i][1] or i)
		for i, values in old.items()
		if i in before and i in after and set(values) - set(new.get(i, {}))
	]
	if not removed and not lost:
		return frappe._("All existing configurations have been preserved.")
	parts = []
	if removed:
		parts.append(frappe._("removed {0}").format(", ".join(removed)))
	if lost:
		parts.append(frappe._("dropped settings of {0}").format(", ".join(lost)))
	return frappe._("Not everything was kept: {0}.").format("; ".join(parts))


'''

REPLY_EDITS = (
	("def _element_label(", KEPT_NOTE + "def _element_label("),
	(
		"def _element_words():\n\treturn {\n",
		'def _element_words():\n\treturn {\n\t\t"message": "the message",\n\t\t"textAnnotation": "the note",\n'
		'\t\t"association": "the link",\n\t\t"dataStoreReference": "the data store",\n\t\t"lane": "the lane",\n',
	),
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
TOOL_EDITS = tuple((_FIXED + tail, _CHECKED + tail) for tail in ("_changes", "_links", "_refs"))


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	# The tool calls kept_note, so the library is edited first.
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", REPLY_EDITS, "def kept_note(")
	apply_edits("Server Script", "ProsAlly – Tool Modify Process v2", "script", TOOL_EDITS, "_replies.kept_note(")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
