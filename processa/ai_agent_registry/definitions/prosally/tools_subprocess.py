"""ProsAlly finds the step or subprocess a request names and draws subprocesses into the diagram."""

import re
from xml.etree import ElementTree as ET

from processa.ai_agent_registry.definitions.prosally.helpers import (
	NS,
	register_namespaces,
)

LIBRARIES_GAP = 60


def take_out_libraries(xml: str) -> tuple[str, list]:
	"""(xml without its Libraries boxes, the boxes with their drawing), so a change to the flow never touches them."""
	if 'scriptLibrary="true"' not in (xml or ""):
		return xml, []
	register_namespaces()
	try:
		root = ET.fromstring(xml)
	except ET.ParseError:
		return xml, []
	bpmn, bpmndi = "{" + NS["bpmn"] + "}", "{" + NS["bpmndi"] + "}"
	libraries = []
	for process in root.iter(bpmn + "process"):
		for box in [child for child in process if is_libraries_box(child)]:
			ids = {e.get("id") for e in box.iter() if e.get("id")}
			process.remove(box)
			for lane in root.iter(bpmn + "lane"):
				for ref in [r for r in lane.findall(bpmn + "flowNodeRef") if (r.text or "").strip() in ids]:
					lane.remove(ref)
			shapes = []
			for plane in root.iter(bpmndi + "BPMNPlane"):
				for drawn in [d for d in plane if d.get("bpmnElement") in ids]:
					plane.remove(drawn)
					shapes.append(ET.tostring(drawn, encoding="unicode"))
			libraries.append(
				{
					"process": process.get("id"),
					"element": ET.tostring(box, encoding="unicode"),
					"shapes": shapes,
				}
			)
	return (_serialize(root), libraries) if libraries else (xml, [])


def put_back_libraries(xml: str, libraries: list) -> str:
	"""xml with each Libraries box back in its process, drawn below everything else and aligned to the left edge."""
	if not libraries or not xml:
		return xml
	register_namespaces()
	root = ET.fromstring(xml)
	bpmn, bpmndi, dc = "{" + NS["bpmn"] + "}", "{" + NS["bpmndi"] + "}", "{" + NS["dc"] + "}"
	processes = {p.get("id"): p for p in root.iter(bpmn + "process")}
	plane = next(root.iter(bpmndi + "BPMNPlane"), None)
	for library in libraries:
		process = processes.get(library["process"]) or next(iter(processes.values()))
		box = ET.fromstring(library["element"])
		process.append(box)
		shapes = [ET.fromstring(s) for s in library["shapes"]]
		own = next((s for s in shapes if s.get("bpmnElement") == box.get("id")), None)
		if plane is None or own is None:
			continue
		bounds = list(plane.iter(dc + "Bounds"))
		left = min((float(b.get("x")) for b in bounds), default=0)
		bottom = max((float(b.get("y")) + float(b.get("height")) for b in bounds), default=0)
		box_bounds = own.find(dc + "Bounds")
		dx = left - float(box_bounds.get("x"))
		dy = bottom + LIBRARIES_GAP - float(box_bounds.get("y"))
		for shape in shapes:
			_shift(shape, dx, dy, lambda px, py: (px, py))
			plane.append(shape)
	return _serialize(root)


def is_libraries_box(element: ET.Element) -> bool:
	return (
		element.tag == "{" + NS["bpmn"] + "}adHocSubProcess"
		and element.get("{" + NS["spiffworkflow"] + "}scriptLibrary") == "true"
	)


def _serialize(root: ET.Element) -> str:
	text = ET.tostring(root, encoding="unicode", xml_declaration=True)
	return re.sub(r"^<\?xml\s[^?]*\?>", '<?xml version="1.0" encoding="UTF-8"?>', text)


def _shift(drawn: ET.Element, dx: float, dy: float, rule) -> None:
	"""Move a shape, with its label, or an edge point by point: each point moves as rule says, then by dx and dy."""
	dc, di = "{" + NS["dc"] + "}", "{" + NS["di"] + "}"
	own = drawn.find(dc + "Bounds")
	pinned = None if own is None else _offset(own, rule)
	for b in drawn.iter(dc + "Bounds"):
		ox, oy = pinned or _offset(b, rule)
		b.set("x", coordinate_text(float(b.get("x")) + ox + dx))
		b.set("y", coordinate_text(float(b.get("y")) + oy + dy))
	for p in drawn.iter(di + "waypoint"):
		ox, oy = _offset(p, rule)
		p.set("x", coordinate_text(float(p.get("x")) + ox + dx))
		p.set("y", coordinate_text(float(p.get("y")) + oy + dy))


def _offset(point: ET.Element, rule) -> tuple:
	x, y = float(point.get("x")), float(point.get("y"))
	new_x, new_y = rule(x, y)
	return new_x - x, new_y - y


def coordinate_text(value: float) -> str:
	return str(int(value)) if value == int(value) else str(round(value, 2))
