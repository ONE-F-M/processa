"""The Testing Agent prepares the test site again once when the sandbox restarted and lost it.

Both agent prompts say so, and the re-test path of the active map gets the same branch. A text edited by hand is left alone."""

import re

import frappe

from processa.agents_sandbox.sandbox.triage_edit import replace_once

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
PROCESS = "Testing Agent"
OLD_SENTENCE = "If either step fails, report the failed step and the output tail exactly; do not continue."
NEW_SENTENCE = (
	"If checkout_pr_head says the sandbox was restarted, call prepare_site once more and then checkout_pr_head again. "
	"For any other failure, or a second one, report the failed step and the output tail exactly; do not continue."
)

OK = '"pr_url" in (rt_checkout_result or {})'
LOST = '"sandbox was restarted" in str(rt_checkout_result)'
# id: (source, target, condition)
FLOWS = {
	"F_rt_ok": ("gw_rt_site", "gw_rt_loop", ""),
	"F_rt_lost": ("gw_rt_site", "rt_prepare_again", LOST),
	"F_rt_failed": ("gw_rt_site", "gw_rt_again", f"not ({OK}) and not ({LOST})"),
	"F_rt_prepared": ("rt_prepare_again", "gw_rt_again", ""),
	"F_rt_retry": ("gw_rt_again", "rt_checkout_again", ""),
	"F_rt_again": ("rt_checkout_again", "gw_rt_loop", ""),
}
# id: (x, y, width, height)
SHAPES = {
	"gw_rt_site": (625, -345, 50, 50),
	"rt_prepare_again": (450, -290, 100, 80),
	"gw_rt_again": (625, -275, 50, 50),
	"rt_checkout_again": (700, -290, 100, 80),
}


def prompt(text):
	return replace_once(text, OLD_SENTENCE, NEW_SENTENCE)


def _element(xml, tag, element_id):
	"""The one element with this id, as written in the XML, or None."""
	found = [m.group(0) for m in re.finditer(rf'<((?:\w+:)?){tag} id="{element_id}".*?</\1{tag}>', xml, re.S)]
	return found[0] if len(found) == 1 else None


def _copy(element, new_id, incoming, outgoing):
	"""The service task again under a new id, with its own flows."""
	element = re.sub(r' id="\w+"', f' id="{new_id}"', element, count=1)
	element = element.replace(' name="', ' name="Again: ', 1)
	element = re.sub(r"(<(?:\w+:)?incoming>)[^<]+", rf"\g<1>{incoming}", element)
	return re.sub(r"(<(?:\w+:)?outgoing>)[^<]+", rf"\g<1>{outgoing}", element)


def _gateway(ns, gateway_id, name, default=""):
	flows = {"F_rt2": ("rt_checkout", "gw_rt_site", ""), **FLOWS}
	ends = "".join(f"<{ns}incoming>{f}</{ns}incoming>" for f, v in flows.items() if v[1] == gateway_id)
	ends += "".join(f"<{ns}outgoing>{f}</{ns}outgoing>" for f, v in flows.items() if v[0] == gateway_id)
	default = f' default="{default}"' if default else ""
	return f'<{ns}exclusiveGateway id="{gateway_id}" name="{name}"{default}>{ends}</{ns}exclusiveGateway>'


def _flow(ns, flow_id):
	source, target, condition = FLOWS[flow_id]
	tag = f'<{ns}sequenceFlow id="{flow_id}" sourceRef="{source}" targetRef="{target}"'
	if not condition:
		return f"{tag} />"
	condition = condition.replace('"', "&quot;")
	return f"{tag}><{ns}conditionExpression>{condition}</{ns}conditionExpression></{ns}sequenceFlow>"


def _diagram(di, dc, dd):
	"""Shapes and straight edges for the added elements."""
	boxes = {"gw_rt_loop": (735, -645, 50, 50), **SHAPES}
	drawn = "".join(
		f'<{di}BPMNShape id="{i}_di" bpmnElement="{i}"><{dc}Bounds x="{x}" y="{y}" width="{w}" height="{h}" /></{di}BPMNShape>'
		for i, (x, y, w, h) in SHAPES.items()
	)
	for flow_id, (source, target, _) in FLOWS.items():
		points = "".join(
			f'<{dd}waypoint x="{x + w // 2}" y="{y + h // 2}" />' for x, y, w, h in (boxes[source], boxes[target])
		)
		drawn += f'<{di}BPMNEdge id="{flow_id}_di" bpmnElement="{flow_id}">{points}</{di}BPMNEdge>'
	return drawn


def bpmn(xml):
	"""The map with a second prepare and checkout on the re-test path, or None."""
	if not xml or "gw_rt_site" in xml:
		return None
	prepare = _element(xml, "serviceTask", "rt_prepare")
	checkout = _element(xml, "serviceTask", "rt_checkout")
	link = re.search(r'<((?:\w+:)?)sequenceFlow id="F_rt2" sourceRef="rt_checkout" targetRef="gw_rt_loop" ?/>', xml)
	joined = re.search(r"<(?:\w+:)?incoming>F_rt2</(?:\w+:)?incoming>", xml)
	plane = re.search(r"</((?:\w+:)?)BPMNPlane>", xml)
	bounds = re.search(r"<((?:\w+:)?)Bounds ", xml)
	waypoint = re.search(r"<((?:\w+:)?)waypoint ", xml)
	flag = re.search(r'(\w+):failOnError="true"', checkout or "")
	if not all((prepare, checkout, link, joined, plane, bounds, waypoint, flag)):
		return None

	ns, spiff = link.group(1), flag.group(1)
	first = checkout.replace(flag.group(0), f'{spiff}:failOnError="false" {spiff}:resultVariable="rt_checkout_result"')
	added = (
		_gateway(ns, "gw_rt_site", "Site ready?", "F_rt_ok")
		+ _copy(prepare, "rt_prepare_again", "F_rt_lost", "F_rt_prepared")
		+ _gateway(ns, "gw_rt_again", "Check out again")
		+ _copy(checkout, "rt_checkout_again", "F_rt_retry", "F_rt_again")
		+ "".join(_flow(ns, f) for f in FLOWS)
	)
	xml = xml.replace(checkout, first)
	xml = xml.replace(link.group(0), link.group(0).replace('targetRef="gw_rt_loop"', 'targetRef="gw_rt_site"') + added)
	xml = xml.replace(joined.group(0), "".join(f"<{ns}incoming>{f}</{ns}incoming>" for f in ("F_rt_ok", "F_rt_again")))
	end = plane.group(0)
	return xml.replace(end, _diagram(plane.group(1), bounds.group(1), waypoint.group(1)) + end)


def execute():
	for name in AGENTS:
		if frappe.db.exists("AI Agent Configuration", name) and (
			new := prompt(frappe.db.get_value("AI Agent Configuration", name, "system_prompt"))
		):
			frappe.db.set_value("AI Agent Configuration", name, "system_prompt", new)

	for model in frappe.get_all(
		"BPMN Process Model", filters={"process_name": PROCESS, "is_active": 1}, fields=["name", "bpmn_xml"]
	):
		if new := bpmn(model.bpmn_xml):
			from processa.api.deploy import compile_process_model

			frappe.db.set_value("BPMN Process Model", model.name, "bpmn_xml", new)
			compile_process_model(model.name)
