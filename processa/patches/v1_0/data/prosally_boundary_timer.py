# ruff: noqa: F821 - import_script gives a library frappe; it has no imports at the top level.


def _set_timer(element, node: dict) -> None:
	"""Attach the new timer event to its step and give it its duration."""
	from xml.etree import ElementTree as ET

	bpmn = "{" + _ns()["bpmn"] + "}"
	element.set("attachedToRef", node["on"])
	if not node["interrupting"]:
		element.set("cancelActivity", "false")
	definition = ET.SubElement(element, bpmn + "timerEventDefinition", {"id": node["id"] + "_timer"})
	duration = ET.SubElement(definition, bpmn + "timeDuration")
	duration.set("{http://www.w3.org/2001/XMLSchema-instance}type", bpmn + "tFormalExpression")
	duration.text = '"' + node["duration"] + '"'


def _timer_problem(root, added: list) -> str:
	"""Why a new timer cannot be written: its step already has one of the same duration."""
	bpmn = "{" + _ns()["bpmn"] + "}"
	for node in (n for n in added if n["type"] == "boundaryEvent"):
		for other in root.iter(bpmn + "boundaryEvent"):
			text = "".join(t.text or "" for t in other.iter(bpmn + "timeDuration")).strip().strip("\"'")
			same_step = other.get("id") != node["id"] and other.get("attachedToRef") == node["on"]
			if same_step and text == node["duration"]:
				return frappe._("That step already has that timer.")
	return ""


def _draw_branch(plane, shapes: dict, box, node: dict, source: str | None) -> None:
	"""Put a timer on its step's lower edge, or the step it leads to below the timer, moving nothing else."""
	from xml.etree import ElementTree as ET

	ns = _ns()
	di, dc = "{" + ns["bpmndi"] + "}", "{" + ns["dc"] + "}"
	if node["type"] == "boundaryEvent":
		x, y, width, height = box(node["on"])
		left, top, width, height = x + width - 54, y + height - 18, 36, 36
	else:
		x, y, _width, _height = box(source)
		width, height = (36, 36) if "Event" in node["type"] else (100, 80)
		left, top = x + 60, y + 60
		if node.get("lane") in shapes:
			top = max(top, box(node["lane"])[1] + 20)
		others = [box(i) for i, s in shapes.items() if s.get("isHorizontal") is None]
		while any(
			left < a + c and a < left + width and top < b + d and b < top + height for a, b, c, d in others
		):
			top += height + 30
	shape = ET.SubElement(plane, di + "BPMNShape", {"id": node["id"] + "_di", "bpmnElement": node["id"]})
	ET.SubElement(shape, dc + "Bounds", x=str(left), y=str(top), width=str(width), height=str(height))
	shapes[node["id"]] = shape
