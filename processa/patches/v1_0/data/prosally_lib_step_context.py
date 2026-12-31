# ProsAlly step context: the context Logix and Docu read for one step, built from a saved map.
# ruff: noqa: F821 - import_script gives a library frappe; it has no imports at the top level.


def _ns():
	return {
		"bpmn": "{http://www.omg.org/spec/BPMN/20100524/MODEL}",
		"serverScript": "{http://spiffworkflow.org/bpmn/schema/1.0/core}serverScript",
		"targetDoctype": "{http://spiffworkflow.org/bpmn/schema/1.0/core}targetDoctype",
		"scriptLibrary": "{http://spiffworkflow.org/bpmn/schema/1.0/core}scriptLibrary",
	}


def script_step_output(conversation, process_model, message, asked):
	"""The reply to a script request for one named step; a script task is handed to Logix."""
	import difflib
	from xml.etree import ElementTree as ET

	from frappe import _

	from processa.a2a import step_jobs

	asked = asked.strip()
	xml = frappe.db.get_value("BPMN Process Model", process_model, "bpmn_xml") if process_model else ""
	if not (xml or "").strip():
		return _script_reply(
			_("Save the map first. Then I can send {0} to Logix.").format(asked or _("the step"))
		)
	if not asked:
		return _script_reply(_("Which step do you want the script for?"))
	named = [e for e in ET.fromstring(xml.strip().encode()).iter() if e.get("name")]
	tasks = {e.get("name"): e.get("id") for e in named if _type_of(e).endswith("Task")}
	name = next((n for n in tasks if n.lower() == asked.lower()), None)
	if not name:
		close = difflib.get_close_matches(asked, list(tasks))
		lines = "".join("\n- " + n for n in close)
		return _script_reply(
			_('I can\'t find a step called "{0}" on the saved map.').format(asked)
			+ (_(" These are the closest:") + lines + "\n\n" if close else " ")
			+ _("Which step do you mean?"),
			[_request_for(message, asked, n) for n in close],
		)
	context = build_step_context(process_model, tasks[name])
	if context["element_type"] != "ScriptTask":
		return _script_reply(
			_("{0} is a {1} and cannot hold a script.").format(name, context["element_type"])
		)
	script = context["current_script"]
	if script and frappe.db.exists("Server Script", script):
		if not frappe.has_permission(
			"Server Script", "read", script, user=frappe.flags.get("requesting_user")
		):
			return _script_reply(
				_("You cannot read the script {0} on {1}, so I did not send it to Logix.").format(
					script, name
				)
			)
	sender = frappe.db.get_value("AI Agent Configuration", {"agent_id": "prosally_agent"}, "name")
	try:
		step_jobs.delegate_step(conversation, "logix_agent", context, message, None, sender)
	except frappe.ValidationError as e:
		return _script_reply(str(e))
	return _script_reply(_("Sending {0} to Logix").format(name))


def _request_for(message, asked, name):
	"""message with the asked step swapped for name in any case, or a plain request naming it."""
	import re

	from frappe import _

	swapped = re.sub(re.escape(asked), lambda _match: name, message, count=1, flags=re.IGNORECASE)
	return _("Write the script for {0}").format(name) if swapped == message else swapped


def _script_reply(text, options=None):
	return {
		"intent": "CLARIFY",
		"action_intent": "SCRIPT_FOR_STEP",
		"response": text,
		"options": options or [],
	}


def build_step_context(process_model, element_id):
	"""The delegation context for one step: the editor's process_context plus its script or form."""
	from xml.etree import ElementTree as ET

	from frappe import _

	ns = _ns()
	model = frappe.db.get_value("BPMN Process Model", process_model, ["bpmn_xml", "process_name"], as_dict=True)
	if not model:
		frappe.throw(_("Process model {0} does not exist.").format(process_model))
	root = ET.fromstring((model.bpmn_xml or "").strip().encode())
	element = next((e for e in root.iter() if e.get("id") == element_id and e.tag.startswith(ns["bpmn"])), None)
	parent = None if element is None else next((p for p in root.iter() if element in list(p)), None)
	if parent is None:
		frappe.throw(_("Element {0} is not on the saved map {1}.").format(element_id, process_model))
	context = {
		"element_id": element_id,
		"element_name": element.get("name") or element_id,
		"element_type": _type_of(element),
		"process_context": _process_context(root, element, parent, process_model, model.process_name),
	}
	if element.tag == ns["bpmn"] + "scriptTask":
		context["current_script"] = element.get(ns["serverScript"]) or ""
	if element.tag == ns["bpmn"] + "userTask":
		context["doctype"] = element.get(ns["targetDoctype"]) or ""
	return context


def _process_context(root, element, parent, process_model, process):
	"""The dict the editor sends as process_context, key for key."""
	ns = _ns()
	in_ad_hoc = parent.tag == ns["bpmn"] + "adHocSubProcess"
	is_library = in_ad_hoc and parent.get(ns["scriptLibrary"]) == "true"
	return {
		"element_id": element.get("id"),
		"element_name": element.get("name") or element.get("id"),
		"element_type": _type_of(element),
		"process_name": parent.get("name") or parent.get("id") or "",
		"process": process or "",
		"process_model": process_model,
		"parent_type": _type_of(parent),
		"shape_kind": "agent_tool" if in_ad_hoc and not is_library else "script_task",
		"is_library": is_library,
		"incoming": _neighbours(root, element, "targetRef", "sourceRef"),
		"outgoing": _neighbours(root, element, "sourceRef", "targetRef"),
	}


def _neighbours(root, element, flow_end, neighbour_end):
	nodes = {e.get("id"): e for e in root.iter() if e.get("id")}
	flows = [f for f in root.iter(_ns()["bpmn"] + "sequenceFlow") if f.get(flow_end) == element.get("id")]
	found = [nodes.get(flow.get(neighbour_end)) for flow in flows]
	return [
		{"id": n.get("id"), "name": n.get("name") or n.get("id"), "type": _type_of(n)}
		for n in found
		if n is not None
	]


def _type_of(element):
	name = element.tag.removeprefix(_ns()["bpmn"])
	return name[0].upper() + name[1:]
