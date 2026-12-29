"""The feedback map reads the record again when a review is due, and leaves one already reviewed."""

import frappe
from lxml import etree

from processa.patches.v1_0.feedback_map_cuts_long_titles_and_retries_only_creation import (
	BPMN,
	DC,
	DI,
	MAP_PATTERN,
	SPIFF,
	WAYPOINT,
	_link,
	_node,
)

SCRIPT = "AI Feedback Review - Check Still Due"
SOURCE = """# Read when the review is due: the rating may have changed, or an older map may hold the record.
OLDER_MAPS = ["AI Response Feedback Handling", "AI Response Feedback Handling - v2"]
row = frappe.db.get_value("AI Response Feedback", doc.name, ["rating", "status", "resolution_details"], as_dict=True)
older = frappe.db.exists(
	"BPMN Process Instance",
	{
		"process_model": ["in", OLDER_MAPS],
		"context_doctype": "AI Response Feedback",
		"context_docname": doc.name,
		"status": ["in", ["Queued", "Active"]],
	},
)
if row.status in ("Reviewed", "Fixed", "Dismissed") or row.resolution_details or older:
	result["due"] = "reviewed"
else:
	result["due"] = "yes" if row.rating == "Negative" else "withdrawn"
"""


def execute():
	if frappe.db.exists("Server Script", SCRIPT):
		frappe.db.set_value("Server Script", SCRIPT, "script", SOURCE)
	else:
		frappe.get_doc(
			{"doctype": "Server Script", "name": SCRIPT, "script_type": "API", "script": SOURCE}
		).insert(ignore_permissions=True)
	for name in frappe.get_all(
		"BPMN Process Model", filters={"name": ["like", MAP_PATTERN], "is_active": 1}, pluck="name"
	):
		_edit_map(name)


def _edit_map(model: str) -> None:
	xml = frappe.db.get_value("BPMN Process Model", model, "bpmn_xml") or ""
	if 'id="check_due"' in xml:
		return
	edited = rewrite(xml)
	if edited is None:
		frappe.log_error(
			title="feedback_map_checks_the_record_when_the_review_is_due: map not as expected",
			message=f"{model} does not go from its review wait to its review; its diagram is left as it is.",
		)
		return
	frappe.db.set_value("BPMN Process Model", model, "bpmn_xml", edited)

	from processa.api.deploy import compile_process_model

	compile_process_model(model)


def rewrite(xml: str) -> str | None:
	"""The map with a record check before the review, or None when it lacks that path."""
	if not xml:
		return None
	root = etree.fromstring(xml.encode())
	by_id = {node.get("id"): node for node in root.iter() if node.get("id")}
	if any(key not in by_id for key in ("wait_review", "ai_review", "f14")):
		return None
	if by_id["f14"].get("sourceRef") != "wait_review" or by_id["f14"].get("targetRef") != "ai_review":
		return None
	_add_check(by_id)
	_draw_check(root)
	return etree.tostring(root, encoding="unicode")


def _add_check(by_id: dict) -> None:
	process = by_id["ai_review"].getparent()
	by_id["f14"].set("targetRef", "check_due")
	_link(by_id["ai_review"], "incoming", "f14", "f_due_review")
	_node(by_id["wait_review"], "incoming").text = "f_due_withdrawn"

	step = _node(process, "scriptTask", id="check_due", name="Check Still Due")
	step.set(f"{{{SPIFF}}}serverScript", SCRIPT)
	step.set(f"{{{SPIFF}}}scriptType", "Server Script")
	step.set(f"{{{SPIFF}}}scriptName", SCRIPT)
	_node(step, "incoming").text = "f14"
	_node(step, "outgoing").text = "f_due"

	gateway = _node(process, "exclusiveGateway", id="gw_due", name="Still due?", default="f_due_review")
	_node(gateway, "incoming").text = "f_due"
	for flow in ("f_due_review", "f_due_reviewed", "f_due_withdrawn"):
		_node(gateway, "outgoing").text = flow

	end = _node(process, "endEvent", id="end_already_reviewed", name="Already reviewed")
	_node(end, "incoming").text = "f_due_reviewed"

	_node(process, "sequenceFlow", id="f_due", sourceRef="check_due", targetRef="gw_due")
	_node(process, "sequenceFlow", id="f_due_review", name="Due", sourceRef="gw_due", targetRef="ai_review")
	for flow, label, target, value in (
		("f_due_reviewed", "Already reviewed", "end_already_reviewed", "reviewed"),
		("f_due_withdrawn", "Rating withdrawn", "wait_review", "withdrawn"),
	):
		edge = _node(process, "sequenceFlow", id=flow, name=label, sourceRef="gw_due", targetRef=target)
		_node(edge, "conditionExpression").text = f'due == "{value}"'


def _draw_check(root) -> None:
	plane = root.find(f".//{{{DI}}}BPMNPlane")
	for edge in plane.findall(f"{{{DI}}}BPMNEdge"):
		if edge.get("bpmnElement") == "f14":
			plane.remove(edge)
	for element, x, y, width, height in (
		("check_due", 1000, 140, 100, 80),
		("gw_due", 1140, 155, 50, 50),
		("end_already_reviewed", 1260, 162, 36, 36),
	):
		shape = etree.SubElement(plane, f"{{{DI}}}BPMNShape", id=f"{element}_di", bpmnElement=element)
		etree.SubElement(shape, f"{{{DC}}}Bounds", x=str(x), y=str(y), width=str(width), height=str(height))
	for flow, points in (
		("f14", ((1050, 272), (1050, 220))),
		("f_due", ((1100, 180), (1140, 180))),
		("f_due_review", ((1165, 205), (1165, 250))),
		("f_due_reviewed", ((1190, 180), (1260, 180))),
		("f_due_withdrawn", ((1165, 155), (1165, 115), (970, 115), (970, 290), (1032, 290))),
	):
		edge = etree.SubElement(plane, f"{{{DI}}}BPMNEdge", id=f"{flow}_di", bpmnElement=flow)
		for x, y in points:
			etree.SubElement(edge, f"{{{WAYPOINT}}}waypoint", x=str(x), y=str(y))
