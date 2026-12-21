"""ProsAlly reports every change it made and says why a confirmed change was not applied.

Edits the replies and map XML libraries and the Modify Process script on the site: an empty lane and a changed
condition count as changes, new settings are not overwritten by old ones, and a task type refused on a map that
is not executable is named. A script without the anchors, or already changed, is left alone.
"""

import frappe

REPLIES = "ProsAlly: Lib Replies"
MAP_XML = "ProsAlly: Lib Map XML"
MODIFY_PATTERN = "ProsAlly%Tool Modify Process%"

LANE_OLD = 're.findall(r"<bpmn:lane\\s([^>]*)>(.*?)</bpmn:lane>", xml or "", re.S)'
LANE_NEW = 're.findall(r"<bpmn:lane\\s([^>]*?)(?:/>|>(.*?)</bpmn:lane>)", xml or "", re.S)'

CONDITIONS_CALL_OLD = "\tlines += _config_lines(previous_xml, xml)\n\tif not lines:\n"
CONDITIONS_CALL_NEW = (
	"\tlines += _config_lines(previous_xml, xml)\n\tlines += _condition_lines(previous_xml, xml)\n\tif not lines:\n"
)

REPLIES_FUNCTIONS = '''

def _condition_lines(previous_xml: str, xml: str) -> list[str]:
	"""Paths whose condition or default status differs between two diagrams, as plain lines."""
	ends, defaults, _lane_of, _lanes_named = _flow_facts(xml)
	old_ends, old_defaults, _old_lane_of, _old_lanes = _flow_facts(previous_xml)
	names = {elem_id: name for elem_id, (_kind, name) in element_names(xml).items()}

	def conditions_by_ends(flow_ends, flow_conditions):
		return {flow_ends[flow]: text for flow, text in flow_conditions.items() if flow in flow_ends}

	before = conditions_by_ends(old_ends, _flow_conditions(previous_xml))
	after = conditions_by_ends(ends, _flow_conditions(xml))
	lines = []
	for pair, text in after.items():
		path = frappe._("the path from {0} to {1}").format(
			quoted(names.get(pair[0]) or pair[0]), quoted(names.get(pair[1]) or pair[1])
		)
		if pair not in before:
			lines.append(frappe._("Set the condition on {0} to: {1}").format(path, text))
		elif before[pair] != text:
			lines.append(frappe._("Changed the condition on {0} to: {1}").format(path, text))
	new_default_ends = {ends[flow] for flow in defaults if flow in ends}
	old_default_ends = {old_ends[flow] for flow in old_defaults if flow in old_ends}
	for pair in sorted(new_default_ends - old_default_ends):
		lines.append(
			frappe._("Made the path from {0} to {1} the default path.").format(
				quoted(names.get(pair[0]) or pair[0]), quoted(names.get(pair[1]) or pair[1])
			)
		)
	return lines
'''

COPY_OLD = (
	'\tfor clark, value in old_data["attrs"].items():\n'
	"\t\tnew_elem.set(clark, value)\n"
	'\tif old_data["extension_elements_xml"]:\n'
	'\t\tnew_ext_el = new_elem.find("{" + _ns()["bpmn"] + "}extensionElements")\n'
	"\t\tif new_ext_el is None:\n"
	'\t\t\tnew_ext_el = ET.SubElement(new_elem, "{" + _ns()["bpmn"] + "}extensionElements")\n'
	'\t\tfor child in ET.fromstring(old_data["extension_elements_xml"]):\n'
	"\t\t\tnew_ext_el.append(child)\n"
)
COPY_NEW = (
	'\tfor clark, value in old_data["attrs"].items():\n'
	"\t\tif clark not in new_elem.attrib:\n"
	"\t\t\tnew_elem.set(clark, value)\n"
	'\tif old_data["extension_elements_xml"]:\n'
	'\t\tnew_ext_el = new_elem.find("{" + _ns()["bpmn"] + "}extensionElements")\n'
	"\t\tif new_ext_el is None:\n"
	'\t\t\tnew_ext_el = ET.SubElement(new_elem, "{" + _ns()["bpmn"] + "}extensionElements")\n'
	"\t\tnew_tags = {child.tag for child in new_ext_el}\n"
	'\t\tfor child in ET.fromstring(old_data["extension_elements_xml"]):\n'
	"\t\t\tif child.tag not in new_tags:\n"
	"\t\t\t\tnew_ext_el.append(child)\n"
)

KIND_OLD = (
	"def keep_process_kind(ir: dict, xml: str) -> None:\n"
	'\t"""Mark ir non-executable, in place, when the diagram being modified is, so its tasks stay None tasks."""\n'
	"\tfrom xml.etree import ElementTree as ET\n"
	"\n"
	'\tif not (xml or "").strip():\n'
	"\t\treturn\n"
	"\tflags = [\n"
	'\t\tp.get("isExecutable", "false").strip().lower()\n'
	'\t\tfor p in ET.fromstring(xml).iter("{" + _ns()["bpmn"] + "}process")\n'
	"\t]\n"
	'\tif flags and "true" not in flags:\n'
	'\t\tir["executable"] = False\n'
)
KIND_NEW = (
	"def keep_process_kind(ir: dict, xml: str) -> list:\n"
	'\t"""Mark ir non-executable, in place, when the diagram being modified is, so its tasks stay None tasks.\n'
	"\n"
	"\tReturns the (name, type) of each typed task the ir asks for that stays a plain task for that reason.\n"
	'\t"""\n'
	"\tfrom xml.etree import ElementTree as ET\n"
	"\n"
	'\tif not (xml or "").strip():\n'
	"\t\treturn []\n"
	"\troot = ET.fromstring(xml)\n"
	"\tflags = [\n"
	'\t\tp.get("isExecutable", "false").strip().lower()\n'
	'\t\tfor p in root.iter("{" + _ns()["bpmn"] + "}process")\n'
	"\t]\n"
	'\tif not flags or "true" in flags:\n'
	"\t\treturn []\n"
	'\tir["executable"] = False\n'
	'\ttyped = ("userTask", "serviceTask", "scriptTask", "manualTask", "businessRuleTask")\n'
	'\tcurrent = {e.get("id"): e.tag.split("}")[-1] for e in root.iter() if e.get("id")}\n'
	"\treturn [\n"
	'\t\t(n.get("name") or n.get("id"), n.get("type"))\n'
	'\t\tfor n in ir.get("nodes") or []\n'
	'\t\tif n.get("type") in typed and current.get(n.get("id")) != n.get("type")\n'
	"\t]\n"
)

MAP_XML_FUNCTIONS = '''

def not_executable_reply(lost: list) -> str:
	"""The reply naming the task types left unchanged because the process is not executable."""
	kinds = {
		"userTask": frappe._("a user task"),
		"serviceTask": frappe._("a service task"),
		"scriptTask": frappe._("a script task"),
		"manualTask": frappe._("a manual task"),
		"businessRuleTask": frappe._("a business rule task"),
	}
	steps = []
	for name, kind in dict.fromkeys(tuple(item) for item in lost):
		steps.append(frappe._("{0} as {1}").format(quoted(name), kinds.get(kind, kind)))
	return frappe._(
		"This process is not executable, so I could not set the task type of {0}. "
		"Task types can only be set once the process is executable: make it executable, then ask again."
	).format(", ".join(steps))
'''

INIT_OLD = "_kept = None\n_code_fixed = False\n"
INIT_NEW = "_kept = None\n_code_fixed = False\n_typed_lost = []\n"
KIND_CALL_OLD = "    _xml_lib.keep_process_kind(ir_dict, current_xml)\n"
KIND_CALL_NEW = "    _typed_lost = _typed_lost + _xml_lib.keep_process_kind(ir_dict, current_xml)\n"
REPLY_OLD = '        if lint_fix:\n            if not _changed and lint_fix["fix"]:\n'
REPLY_NEW = (
	"        if _typed_lost:\n"
	"            if _changed:\n"
	'                _reply = _reply + "\\n\\n" + _xml_lib.not_executable_reply(_typed_lost)\n'
	"            else:\n"
	"                _reply = _xml_lib.not_executable_reply(_typed_lost)\n" + REPLY_OLD
)


def execute():
	_edit_library(REPLIES, patched_replies)
	_edit_library(MAP_XML, patched_map_xml)
	for name in frappe.get_all("Server Script", filters={"name": ["like", MODIFY_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched_modify(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched_modify(text))


def patched_replies(text: str) -> str:
	"""The replies library reading empty lanes and reporting changed conditions; unchanged when done."""
	if "def _condition_lines" in text or text.count(LANE_OLD) != 2 or text.count(CONDITIONS_CALL_OLD) != 1:
		return text
	text = text.replace(LANE_OLD, LANE_NEW).replace(CONDITIONS_CALL_OLD, CONDITIONS_CALL_NEW, 1)
	return text.rstrip("\n") + "\n" + REPLIES_FUNCTIONS


def patched_map_xml(text: str) -> str:
	"""The map XML library keeping new settings and naming refused task types; unchanged when done."""
	if "def not_executable_reply" in text or text.count(COPY_OLD) != 1 or text.count(KIND_OLD) != 1:
		return text
	text = text.replace(COPY_OLD, COPY_NEW, 1).replace(KIND_OLD, KIND_NEW, 1)
	return text.rstrip("\n") + "\n" + MAP_XML_FUNCTIONS


def patched_modify(text: str) -> str:
	"""The Modify Process script replying with the refused task types; unchanged when done or an anchor is missing."""
	anchors = (INIT_OLD, KIND_CALL_OLD, REPLY_OLD)
	if "_typed_lost" in text or any(text.count(anchor) != 1 for anchor in anchors):
		return text
	text = text.replace(INIT_OLD, INIT_NEW, 1).replace(KIND_CALL_OLD, KIND_CALL_NEW, 1)
	return text.replace(REPLY_OLD, REPLY_NEW, 1)


def _edit_library(name: str, patched) -> None:
	text = frappe.db.get_value("Server Script", name, "script")
	if text is not None and patched(text) != text:
		frappe.db.set_value("Server Script", name, "script", patched(text))
