"""The feedback map cuts a long Work Item title, retries only a failed creation and reviews one at a time."""

import json
import re

import frappe
from lxml import etree

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

MAP_PATTERN = "AI Response Feedback Handling%"
SCRIPT = "AI Feedback Review - Record Review Failure"
RETRY_LINE = 'result["retry"] = attempts < MAX_REVIEW_ATTEMPTS'
LINK_ONLY_LINE = 'result["link_only"] = task_data.get("review_result") not in (None, "")'
OWNER_SCRIPT = "AI Feedback — Resolve Process Owner"
OWNER_LINE = 'result["assigned_user"] = owner'
# Reviews start ten minutes apart, so each one's work item search sees what the ones before it made.
SLOT_LINES = """created = frappe.utils.get_datetime(doc.creation)
wake = frappe.utils.convert_utc_to_system_timezone(created.replace(hour=5, minute=0, second=0, microsecond=0)).replace(tzinfo=None)
since = wake if created >= wake else frappe.utils.add_days(wake, -1)
ahead = frappe.db.count(
	"AI Response Feedback", [["rating", "=", "Negative"], ["creation", ">=", since], ["creation", "<", created]]
)
result["review_offset"] = 10 * min(ahead, 100)"""
WAKE_TIME = '"T05:00:00+00:00"'
SLOT_TIME = '"T%02d:%02d:00+00:00" % divmod(300 + review_offset, 60)'

NAME = "(frappe.db.get_value('User', doc.rated_by, 'first_name') or doc.rated_by)"
FULL_TITLE = "'[' ~ " + NAME + " ~ '] ' ~ task_data.review_result.new_work_item.title"
TITLE = "{{ (" + FULL_TITLE + ")[:140] }}"
LONG_TITLE = (
	"{% set full = " + FULL_TITLE + " %}{% if full|length > 140 %}<p><strong>Title:</strong><br>{{ full | e }}</p>{% endif %}"
)

# Templates may not call get_url, so the record links use get_url_to_form.
LINK = re.compile(r"frappe\.utils\.get_url\('/app/(ai-response-feedback|ai-agent-run)/' ~ (doc\.\w+)\)")
FORMS = {"ai-response-feedback": "AI Response Feedback", "ai-agent-run": "AI Agent Run"}

BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
SPIFF = "http://spiffworkflow.org/bpmn/schema/1.0/core"
DI = "http://www.omg.org/spec/BPMN/20100524/DI"
DC = "http://www.omg.org/spec/DD/20100524/DC"
WAYPOINT = "http://www.omg.org/spec/DD/20100524/DI"


def execute():
	# The map reads what each added line sets, so it is left alone unless both scripts carry theirs.
	for script, anchor, added in ((SCRIPT, RETRY_LINE, LINK_ONLY_LINE), (OWNER_SCRIPT, OWNER_LINE, SLOT_LINES)):
		if not frappe.db.exists("Server Script", script):
			return
		apply_edits("Server Script", script, "script", ((anchor, anchor + "\n" + added),), added)
		if added not in frappe.db.get_value("Server Script", script, "script"):
			return
	for name in frappe.get_all(
		"BPMN Process Model", filters={"name": ["like", MAP_PATTERN], "is_active": 1}, pluck="name"
	):
		_edit_map(name)


def _edit_map(model: str) -> None:
	xml = frappe.db.get_value("BPMN Process Model", model, "bpmn_xml") or ""
	if 'id="gw_retry_step"' in xml:
		return
	edited = rewrite(xml)
	if edited is None:
		frappe.log_error(
			title="feedback_map_cuts_long_titles_and_retries_only_creation: map not as expected",
			message=f"{model} does not carry the steps this patch changes; its diagram is left as it is.",
		)
		return
	frappe.db.set_value("BPMN Process Model", model, "bpmn_xml", edited)

	from processa.api.deploy import compile_process_model

	compile_process_model(model)


def rewrite(xml: str) -> str | None:
	"""The map with a cut title and a creation-only retry, or None when it lacks a step this changes."""
	if not xml:
		return None
	root = etree.fromstring(xml.encode())
	by_id = {node.get("id"): node for node in root.iter() if node.get("id")}
	needed = ("create_work_item", "gw_retry", "wait_review", "find_duplicate", "f19")
	if any(key not in by_id for key in needed) or by_id["f19"].get("targetRef") != "wait_review":
		return None
	wake = by_id["wait_review"].find(f".//{{{BPMN}}}timeDate")
	if wake is None or WAKE_TIME not in wake.text:
		return None
	wake.text = wake.text.replace(WAKE_TIME, SLOT_TIME)
	_cut_title(by_id["create_work_item"])
	_add_creation_retry(by_id)
	_draw_creation_retry(root)
	_allow_links(root)
	return etree.tostring(root, encoding="unicode")


def _allow_links(root) -> None:
	for node in root.iter():
		for key, value in node.attrib.items():
			if LINK.search(value):
				node.set(key, LINK.sub(lambda m: f"frappe.utils.get_url_to_form('{FORMS[m[1]]}', {m[2]})", value))


def _cut_title(step) -> None:
	key = f"{{{SPIFF}}}connectorParams"
	params = json.loads(step.get(key))
	params["title"] = TITLE
	params["description"] = LONG_TITLE + params["description"]
	step.set(key, json.dumps(params))


def _add_creation_retry(by_id: dict) -> None:
	process = by_id["gw_retry"].getparent()
	by_id["f19"].set("targetRef", "gw_retry_step")
	_link(by_id["wait_review"], "incoming", "f19", "f_retry_review")

	gateway = _node(process, "exclusiveGateway", id="gw_retry_step", name="Review done?", default="f_retry_review")
	for tag, flow in (("incoming", "f19"), ("outgoing", "f_retry_review"), ("outgoing", "f_retry_create")):
		_node(gateway, tag).text = flow

	timer = _node(process, "intermediateCatchEvent", id="wait_create", name="Wait, then create again")
	_node(timer, "incoming").text = "f_retry_create"
	_node(timer, "outgoing").text = "f_retry_link"
	copy = etree.fromstring(etree.tostring(by_id["wait_review"].find(f"{{{BPMN}}}timerEventDefinition")))
	copy.set("id", "wait_create_timer")
	timer.append(copy)
	_node(by_id["find_duplicate"], "incoming").text = "f_retry_link"

	_node(process, "sequenceFlow", id="f_retry_review", name="Review again", sourceRef="gw_retry_step", targetRef="wait_review")
	create = _node(
		process, "sequenceFlow", id="f_retry_create", name="Create again", sourceRef="gw_retry_step", targetRef="wait_create"
	)
	_node(create, "conditionExpression").text = "link_only == True"
	_node(process, "sequenceFlow", id="f_retry_link", sourceRef="wait_create", targetRef="find_duplicate")


def _node(parent, tag: str, **attributes):
	return etree.SubElement(parent, f"{{{BPMN}}}{tag}", attributes)


def _link(node, tag: str, old: str, new: str) -> None:
	for child in node.findall(f"{{{BPMN}}}{tag}"):
		if child.text == old:
			child.text = new


def _draw_creation_retry(root) -> None:
	plane = root.find(f".//{{{DI}}}BPMNPlane")
	for edge in plane.findall(f"{{{DI}}}BPMNEdge"):
		if edge.get("bpmnElement") == "f19":
			plane.remove(edge)
	for element, x, y, size in (("gw_retry_step", 1500, 500, 50), ("wait_create", 1640, 507, 36)):
		shape = etree.SubElement(plane, f"{{{DI}}}BPMNShape", id=f"{element}_di", bpmnElement=element)
		etree.SubElement(shape, f"{{{DC}}}Bounds", x=str(x), y=str(y), width=str(size), height=str(size))
	for flow, points in (
		("f19", ((1525, 445), (1525, 500))),
		("f_retry_review", ((1500, 525), (1050, 525), (1050, 308))),
		("f_retry_create", ((1550, 525), (1640, 525))),
		("f_retry_link", ((1676, 525), (1795, 525), (1795, 325))),
	):
		edge = etree.SubElement(plane, f"{{{DI}}}BPMNEdge", id=f"{flow}_di", bpmnElement=flow)
		for x, y in points:
			etree.SubElement(edge, f"{{{WAYPOINT}}}waypoint", x=str(x), y=str(y))
