# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def with_durations(ir: dict, xml: str) -> dict:
	"""ir with the duration on each timer node of a drawn map, which tells the writer it can be changed."""
	from xml.etree import ElementTree as ET

	# A map with no drawing is compiled again, which does not keep a changed duration.
	if "BPMNPlane" not in xml:
		return ir
	bpmn = "{" + _ns()["bpmn"] + "}"
	timers = {}
	for element in ET.fromstring(xml).iter():
		text = element.findtext(f"{bpmn}timerEventDefinition/{bpmn}timeDuration")
		if text:
			timers[element.get("id")] = text.strip().strip('"')
	for node in ir["nodes"]:
		if node["id"] in timers:
			node["duration"] = timers[node["id"]]
	return ir


def apply_durations(xml: str, operations: list) -> str:
	"""xml with the duration of each set_duration operation written to its timer, quoted as it was."""
	from xml.etree import ElementTree as ET

	changes = {
		o.get("id"): str(o.get("duration")).strip().upper()
		for o in operations
		if o.get("op") == "set_duration"
	}
	if not changes:
		return xml
	register_namespaces()
	root = ET.fromstring(xml)
	bpmn = "{" + _ns()["bpmn"] + "}"
	for element in root.iter():
		timer = element.find(f"{bpmn}timerEventDefinition/{bpmn}timeDuration")
		if element.get("id") in changes and timer is not None:
			quote = '"' if (timer.text or "").strip().startswith('"') else ""
			timer.text = quote + changes[element.get("id")] + quote
	return ET.tostring(root, encoding="unicode", xml_declaration=True)
