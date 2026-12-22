"""ProsAlly lists the conditions it saved and names the task types a redraw left plain.

Edits the replies and map XML libraries and the Generate Process script on the site.
A script without the anchors, or already changed, is left alone.
"""

import frappe

REPLIES = "ProsAlly: Lib Replies"
MAP_XML = "ProsAlly: Lib Map XML"
GENERATE_PATTERN = "ProsAlly%Tool Generate Process%"

OPERATIONS_OLD = "\t\tlines = _operation_lines(previous_xml, operations)\n"
OPERATIONS_NEW = (
	OPERATIONS_OLD + "\t\tlines = list(dict.fromkeys(lines + _condition_lines(previous_xml, xml)))\n"
)
QUOTED_OLD = "def quoted(name: str) -> str:\n\treturn '\"' + name + '\"'\n"
QUOTED_NEW = "def quoted(name: str) -> str:\n\timport html\n\n\treturn '\"' + html.unescape(name) + '\"'\n"

MAP_XML_FUNCTIONS = '''

def task_types_dropped(previous_xml: str, xml: str) -> list:
	"""The (name, type) of each typed task in previous_xml that xml draws as a plain task."""
	from xml.etree import ElementTree as ET

	if not (previous_xml or "").strip() or not (xml or "").strip():
		return []
	ns = "{" + _ns()["bpmn"] + "}"
	typed = ("userTask", "serviceTask", "scriptTask", "manualTask", "businessRuleTask")
	plain = {e.get("name") for e in ET.fromstring(xml).iter(ns + "task") if e.get("name")}
	return [
		(e.get("name"), kind)
		for kind in typed
		for e in ET.fromstring(previous_xml).iter(ns + kind)
		if e.get("name") in plain
	]
'''

NOTE_OLD = "    note = topology_note\n"
NOTE_NEW = NOTE_OLD + '    _dropped = _xml_lib.task_types_dropped(turn.get("current_xml", ""), best_xml)\n'
RESPONSE_OLD = "_replies.not_done_note(_not_done) + _checked_note"
RESPONSE_NEW = (
	RESPONSE_OLD + ' + ("\\n\\n" + _xml_lib.not_executable_reply(_dropped) if _dropped else "")'
)


def execute():
	_edit_script(REPLIES, patched_replies)
	_edit_script(MAP_XML, patched_map_xml)
	for name in frappe.get_all("Server Script", filters={"name": ["like", GENERATE_PATTERN]}, pluck="name"):
		_edit_script(name, patched_generate)


def patched_replies(text: str) -> str:
	"""The replies library listing conditions after operations; unchanged when done."""
	if OPERATIONS_NEW in text or any(text.count(old) != 1 for old in (OPERATIONS_OLD, QUOTED_OLD)):
		return text
	return text.replace(OPERATIONS_OLD, OPERATIONS_NEW, 1).replace(QUOTED_OLD, QUOTED_NEW, 1)


def patched_map_xml(text: str) -> str:
	"""The map XML library finding dropped task types; unchanged when done."""
	if "def task_types_dropped" in text or "def not_executable_reply" not in text:
		return text
	return text.rstrip("\n") + "\n" + MAP_XML_FUNCTIONS


def patched_generate(text: str) -> str:
	"""The Generate Process script naming dropped task types; unchanged when done or an anchor is missing."""
	if "_dropped" in text or any(text.count(old) != 1 for old in (NOTE_OLD, RESPONSE_OLD)):
		return text
	return text.replace(NOTE_OLD, NOTE_NEW, 1).replace(RESPONSE_OLD, RESPONSE_NEW, 1)


def _edit_script(name: str, patched) -> None:
	text = frappe.db.get_value("Server Script", name, "script")
	if text is not None and patched(text) != text:
		frappe.db.set_value("Server Script", name, "script", patched(text))
