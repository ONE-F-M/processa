# Copyright (c) 2026, one-fm and contributors
"""The step context Logix and Docu read, built from a saved map instead of the open editor."""

from xml.etree import ElementTree as ET

import frappe
from frappe import _

from processa.ai_agent_registry.definitions.logix.helpers import SERVER_SCRIPT_ATTR
from processa.ai_agent_registry.definitions.prosally.helpers import NS
from processa.ai_agent_registry.definitions.prosally.tools_subprocess import is_libraries_box

BPMN = "{" + NS["bpmn"] + "}"
TARGET_DOCTYPE_ATTR = "{" + NS["spiffworkflow"] + "}targetDoctype"


def build_step_context(process_model: str, element_id: str) -> dict:
	"""The delegation context for one step: the editor's process_context plus its script or form."""
	model = frappe.db.get_value(
		"BPMN Process Model", process_model, ["bpmn_xml", "process_name"], as_dict=True
	)
	if not model:
		frappe.throw(_("Process model {0} does not exist.").format(process_model))
	root = ET.fromstring((model.bpmn_xml or "").strip().encode())
	element = next((e for e in root.iter() if e.get("id") == element_id and e.tag.startswith(BPMN)), None)
	parent = None if element is None else next((p for p in root.iter() if element in list(p)), None)
	if parent is None:
		frappe.throw(_("Element {0} is not on the saved map {1}.").format(element_id, process_model))
	context = {
		"element_id": element_id,
		"element_name": element.get("name") or element_id,
		"element_type": _type_of(element),
		"process_context": _process_context(root, element, parent, process_model, model.process_name),
	}
	if element.tag == BPMN + "scriptTask":
		context["current_script"] = element.get(SERVER_SCRIPT_ATTR) or ""
	if element.tag == BPMN + "userTask":
		context["doctype"] = element.get(TARGET_DOCTYPE_ATTR) or ""
	return context


def _process_context(root, element, parent, process_model: str, process: str | None) -> dict:
	"""The dict the editor sends as process_context, key for key."""
	is_library = is_libraries_box(parent)
	is_agent_tool = parent.tag == BPMN + "adHocSubProcess" and not is_library
	return {
		"element_id": element.get("id"),
		"element_name": element.get("name") or element.get("id"),
		"element_type": _type_of(element),
		"process_name": parent.get("name") or parent.get("id") or "",
		"process": process or "",
		"process_model": process_model,
		"parent_type": _type_of(parent),
		"shape_kind": "agent_tool" if is_agent_tool else "script_task",
		"is_library": is_library,
		"incoming": _neighbours(root, element, flow_end="targetRef", neighbour_end="sourceRef"),
		"outgoing": _neighbours(root, element, flow_end="sourceRef", neighbour_end="targetRef"),
	}


def _neighbours(root, element, flow_end: str, neighbour_end: str) -> list:
	nodes = {e.get("id"): e for e in root.iter() if e.get("id")}
	flows = [f for f in root.iter(BPMN + "sequenceFlow") if f.get(flow_end) == element.get("id")]
	found = (nodes.get(flow.get(neighbour_end)) for flow in flows)
	return [
		{"id": n.get("id"), "name": n.get("name") or n.get("id"), "type": _type_of(n)}
		for n in found
		if n is not None
	]


def _type_of(element) -> str:
	name = element.tag.removeprefix(BPMN)
	return name[0].upper() + name[1:]
