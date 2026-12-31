# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def explain_about(current_xml: str, diagram_name: str, to_ir) -> tuple[str, str]:
	"""(reply, "") when there is nothing to explain from, else ("", the diagram to explain from)."""
	import json
	import re
	from xml.etree import ElementTree as ET

	unread = frappe._("I could not read the diagram just now. Please try again.")
	empty = frappe._(
		"There is no diagram yet, so there is nothing to explain. Describe the process and I can draw it."
	)
	if not current_xml.strip():
		return (unread if diagram_name else empty), ""
	try:
		ET.fromstring(current_xml)
	except ET.ParseError:
		return unread, ""
	if not re.search(r"<(?:\w+:)?(?:\w*[Tt]ask|subProcess|callActivity|\w+Gateway)\b", current_xml):
		return empty, ""
	# The IR leaves out event definitions, so a map with timers or messages is read from its XML.
	ir = None if "EventDefinition" in current_xml else to_ir(current_xml)
	drawing = r"<(?:\w+:)?BPMNDiagram\b.*?</(?:\w+:)?BPMNDiagram>"
	about = json.dumps(ir) if ir else re.sub(drawing, "", current_xml, flags=re.S)[:60000]
	rule = "If asked about a time limit, say plainly whether the diagram shows a timer or deadline, and name the steps you checked."
	return "", about + "\n\n" + rule
