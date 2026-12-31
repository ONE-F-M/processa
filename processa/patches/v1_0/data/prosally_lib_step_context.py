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


def work_plan_output(conversation, turn, confirmed):
	"""The work plan for the map on the canvas, or the plan after an answer; None when the turn is neither."""
	message = (turn.get("user_text") or "").strip()
	if confirmed == "BUILD_ALL":
		return _plan_reply(_new_plan(conversation, turn), "")
	plan = None if confirmed else _open_plan(conversation)
	if not plan or not message:
		return None
	step = next(s for s in plan["steps"] if s["status"] == "Needs your answer")
	step["brief"] += "\n\nThe person's answer:\n" + message
	step["status"] = _first_status(step["needs"], plan["steps"])
	return _plan_reply(plan, step["step"])


def _new_plan(conversation, turn):
	"""Every step of the canvas map that still needs a form or a script, forms first, at most 20."""
	from xml.etree import ElementTree as ET

	xml = (turn.get("current_xml") or "").strip()
	root = ET.fromstring(xml.encode()) if xml else ET.Element("definitions")
	parents = {child: parent for parent in root.iter() for child in parent}
	found = [(e, _needs(e, parents.get(e))) for e in root.iter()]
	found = sorted([f for f in found if f[1]], key=lambda f: f[1] != "Form")
	said = _said(conversation, turn)
	steps = []
	for element, needs in found[:20]:
		name = element.get("name") or element.get("id")
		step = {"element_id": element.get("id"), "step": name, "needs": needs}
		step["agent"] = "Docu" if needs == "Form" else "Logix"
		step["brief"] = _step_brief(root, element, needs, said, turn, [s["step"] for s in steps])
		steps.append(step)
	for step in steps:
		step["status"] = _first_status(step["needs"], steps)
	unclear = next((s for s in steps if not _is_said(s["step"], said)), None)
	if unclear:
		unclear["status"] = "Needs your answer"
	process = next((e.get("name") for e in root.iter(_ns()["bpmn"] + "process") if e.get("name")), "")
	return {"process": turn.get("process_name") or process, "steps": steps, "left": len(found) - len(steps)}


def _needs(element, parent):
	"""Form for a user task with no form, Script for a script task with no script, else an empty string."""
	ns = _ns()
	if parent is not None and parent.get(ns["scriptLibrary"]) == "true":
		return ""
	if element.tag == ns["bpmn"] + "userTask" and not element.get(ns["targetDoctype"]):
		return "Form"
	if element.tag == ns["bpmn"] + "scriptTask" and not element.get(ns["serverScript"]):
		return "Script"
	return ""


def _said(conversation, turn):
	"""What the person wrote in this chat and the company documents found for it, as one text."""
	messages = frappe.get_all(
		"Chat Message",
		filters={"conversation": conversation, "message_type": "User"},
		order_by="creation asc",
		pluck="text",
	)
	documents = [d.get("title", "") + "\n" + d.get("excerpt", "") for d in turn.get("dms_documents") or []]
	return "\n".join([m for m in [*messages, turn.get("user_text"), *documents] if m])


def _step_brief(root, element, needs, said, turn, earlier):
	"""What the agent of one step is told: the step, its neighbours, what was said and the files."""
	before = ", ".join(n["name"] for n in _neighbours(root, element, "targetRef", "sourceRef"))
	after = ", ".join(n["name"] for n in _neighbours(root, element, "sourceRef", "targetRef"))
	lines = [
		("Propose the form for the step " if needs == "Form" else "Write the script for the step ")
		+ (element.get("name") or element.get("id"))
		+ ".",
		"It comes after: " + (before or "nothing") + ". It goes to: " + (after or "nothing") + ".",
		"What the person said and the company documents found:\n" + said,
	]
	if turn.get("files"):
		lines.append("Files attached in this chat: " + ", ".join(turn["files"]))
	if needs == "Script" and earlier:
		lines.append("Use the fields of the forms proposed for these earlier steps: " + ", ".join(earlier))
	return "\n\n".join(lines)


def _is_said(name, said):
	"""True when every word of the step name longer than three letters is in what was said."""
	import re

	words = [w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 3]
	return bool(words) and all(w in said.lower() for w in words)


def _first_status(needs, steps):
	return "Waits for forms" if needs == "Script" and any(s["needs"] == "Form" for s in steps) else "Queued"


def _open_plan(conversation):
	"""The work plan of the last ProsAlly reply when one of its steps still needs an answer, else None."""
	last = frappe.get_all(
		"Chat Message",
		filters={"conversation": conversation, "message_type": "Bot"},
		fields=["metadata"],
		order_by="creation desc",
		limit=1,
	)
	result = frappe.parse_json(last[0].metadata or "{}").get("agent_result") if last else None
	plan = (result or {}).get("work_plan")
	if plan and any(s["status"] == "Needs your answer" for s in plan["steps"]):
		return plan
	return None


def _plan_reply(plan, answered):
	"""The reply and the work plan table for plan; answered names the step whose question was just answered."""
	from frappe import _

	steps = plan["steps"]
	if not steps:
		text = _("Every step already has its form or script.")
		return {"intent": "CLARIFY", "action_intent": "BUILD_ALL", "response": text, "options": []}
	lines = [
		_("{0} is queued.").format(answered)
		if answered
		else _("The map is saved. 1 step needs a form or a script. I am sending it to Docu and Logix now.")
		if len(steps) == 1
		else _(
			"The map is saved. {0} steps need a form or a script. I am sending them to Docu and Logix now."
		).format(len(steps))
	]
	if plan["left"] and not answered:
		lines.append(_("{0} more steps are left for the next pass.").format(plan["left"]))
	can_script = frappe.has_permission("Server Script", "create", user=frappe.flags.get("requesting_user"))
	if not can_script and any(s["needs"] == "Script" for s in steps):
		lines.append(
			_("Scripts will be drafted, but only someone who can create Server Scripts can apply them.")
		)
	unclear = next((s["step"] for s in steps if s["status"] == "Needs your answer"), None)
	if unclear:
		lines.append(_("One question first: what should {0} do? Nothing in our chat says.").format(unclear))
	return {
		"intent": "CLARIFY",
		"action_intent": "BUILD_ALL",
		"response": "\n\n".join(lines),
		"options": [],
		"table": _plan_table(plan),
		"work_plan": plan,
	}


def _plan_table(plan):
	from frappe import _

	themes = {"Needs your answer": "orange"}
	labels = {
		"Form": _("Form"),
		"Script": _("Script"),
		"Queued": _("Queued"),
		"Waits for forms": _("Waits for forms"),
		"Needs your answer": _("Needs your answer"),
	}
	columns = [("step", _("Step")), ("needs", _("Needs")), ("agent", _("Agent")), ("status", _("Status"))]
	return {
		"title": _("Work plan: {0}").format(plan["process"]),
		"columns": [{"key": key, "label": label, "badge": key == "status"} for key, label in columns],
		"rows": [
			{
				"step": s["step"],
				"needs": labels[s["needs"]],
				"agent": s["agent"],
				"status": labels[s["status"]],
				"status_theme": themes.get(s["status"], "gray"),
			}
			for s in plan["steps"]
		],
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
