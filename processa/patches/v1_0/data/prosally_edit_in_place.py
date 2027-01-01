# ruff: noqa: F821 - import_script gives a library frappe; it has no imports at the top level.


def ir_beside_fixed_elements(xml: str) -> dict | None:
	"""The IR of the editable part when boundary events or data stores are what the IR cannot hold, else None."""
	import re
	from xml.etree import ElementTree as ET

	if not re.search(r"<(?:[\w.-]+:)?(?:boundaryEvent|dataStoreReference)\b", xml):
		return None
	register_namespaces()
	root = ET.fromstring(xml)
	bpmn = "{" + _ns()["bpmn"] + "}"
	for process in root.iter(bpmn + "process"):
		fixed = {e.get("id") for e in process if e.tag in (bpmn + "boundaryEvent", bpmn + "dataStoreReference")}  # fmt: skip
		for child in list(process):
			if child.get("id") in fixed or child.get("sourceRef") in fixed:
				process.remove(child)
	return xml_to_ir(ET.tostring(root, encoding="unicode"))


def write_edit(xml: str, before: dict, after: dict) -> tuple[str | None, str]:
	"""(xml with only what differs between the two IRs rewritten, "") or (None, why it cannot be)."""
	from xml.etree import ElementTree as ET

	register_namespaces()
	root = ET.fromstring(xml)
	bpmn = "{" + _ns()["bpmn"] + "}"
	process = next(iter(root.iter(bpmn + "process")))
	old_nodes, new_nodes = ({n["id"]: n for n in ir["nodes"]} for ir in (before, after))
	old_flows, new_flows = (
		{f.get("id") or f"flow_{f['from']}_{f['to']}": f for f in ir["flows"]} for ir in (before, after)
	)
	if [lane["id"] for lane in before["lanes"]] != [lane["id"] for lane in after["lanes"]]:
		return None, frappe._(
			"Adding or removing a lane is not possible on this map without drawing it again."
		)
	if any(old_nodes[i].get("children") != n.get("children") for i, n in new_nodes.items() if i in old_nodes):
		return None, frappe._("Changing the inside of a sub-process is not possible on this map.")
	gone = (set(old_nodes) - set(new_nodes)) | (set(old_flows) - set(new_flows))
	_drop_elements(root, gone)
	elements = {e.get("id"): e for e in process.iter() if e.get("id")}
	for node_id, node in new_nodes.items():
		element = elements.get(node_id)
		if element is None:
			element = elements[node_id] = ET.SubElement(process, bpmn + node["type"], {"id": node_id})
			if node.get("documentation"):
				ET.SubElement(element, bpmn + "documentation").text = node["documentation"]
		element.tag = bpmn + node["type"]
		if node.get("name") or element.get("name"):
			element.set("name", node.get("name") or "")
		if node.get("lane") != old_nodes.get(node_id, {}).get("lane"):
			_set_lane(root, node_id, node.get("lane"))
	moved = []
	for flow_id, flow in new_flows.items():
		old = old_flows.get(flow_id)
		if flow == old:
			continue
		element = elements.get(flow_id)
		if element is None:
			element = ET.SubElement(process, bpmn + "sequenceFlow", {"id": flow_id})
		if not old or (old["from"], old["to"]) != (flow["from"], flow["to"]):
			moved.append((flow_id, flow))
		_set_flow(elements, element, flow, old or {})
	added = [n for i, n in new_nodes.items() if i not in old_nodes]
	reached = {f["to"] for f in new_flows.values()}
	if any(n["type"] != "startEvent" and n["id"] not in reached for n in added):
		return None, frappe._("A new step would be left with no way into it, so nothing was changed.")
	_draw(root, added, new_flows, moved)
	for element in root.iter():
		refs = [element.get("sourceRef"), element.get("targetRef"), element.get("attachedToRef")]
		if element.tag in (bpmn + "sourceRef", bpmn + "targetRef"):
			refs.append((element.text or "").strip())
		if gone.intersection(refs):
			return None, frappe._(
				"A boundary event or data link is still attached to a step this would remove."
			)
	return ET.tostring(root, encoding="unicode", xml_declaration=True), ""


def _drop_elements(root, gone: set) -> None:
	"""Take the elements out of the process, their lanes, their neighbours' arrow lists and the drawing."""
	for parent in list(root.iter()):
		for child in list(parent):
			tag = child.tag.split("}")[-1]
			listed = tag in ("flowNodeRef", "incoming", "outgoing") and (child.text or "").strip() in gone
			if listed or child.get("id") in gone or child.get("bpmnElement") in gone:
				parent.remove(child)


def _set_lane(root, node_id: str, lane_id: str | None) -> None:
	from xml.etree import ElementTree as ET

	bpmn = "{" + _ns()["bpmn"] + "}"
	for lane in root.iter(bpmn + "lane"):
		for ref in [r for r in lane.findall(bpmn + "flowNodeRef") if (r.text or "").strip() == node_id]:
			lane.remove(ref)
		if lane.get("id") == lane_id:
			ET.SubElement(lane, bpmn + "flowNodeRef").text = node_id


def _set_flow(elements: dict, element, flow: dict, old: dict) -> None:
	"""Write an arrow's ends, name, condition and default mark, and keep both ends' arrow lists in step."""
	from xml.etree import ElementTree as ET

	bpmn = "{" + _ns()["bpmn"] + "}"
	flow_id = element.get("id")
	for end, attribute, side in (("from", "sourceRef", "outgoing"), ("to", "targetRef", "incoming")):
		element.set(attribute, flow[end])
		previous = elements.get(old.get(end))
		if previous is not None and old[end] != flow[end]:
			for ref in [r for r in previous.findall(bpmn + side) if r.text == flow_id]:
				previous.remove(ref)
		node = elements[flow[end]]
		if not any(r.text == flow_id for r in node.findall(bpmn + side)):
			ET.SubElement(node, bpmn + side).text = flow_id
	if flow.get("name") or element.get("name"):
		element.set("name", flow.get("name") or "")
	if flow.get("condition") != old.get("condition"):
		for condition in element.findall(bpmn + "conditionExpression"):
			element.remove(condition)
		if flow.get("condition"):
			ET.SubElement(element, bpmn + "conditionExpression").text = flow["condition"]
	source = elements[flow["from"]]
	if flow.get("default"):
		source.set("default", flow_id)
	elif old.get("default") and source.get("default") == flow_id:
		del source.attrib["default"]


def _draw(root, added: list, flows: dict, moved: list) -> None:
	"""Place each new step after its predecessor, making room to the right, then draw the rerouted arrows."""
	from xml.etree import ElementTree as ET

	ns = _ns()
	di, dc, way = "{" + ns["bpmndi"] + "}", "{" + ns["dc"] + "}", "{" + ns["di"] + "}"
	plane = next(iter(root.iter(di + "BPMNPlane")))
	shapes = {s.get("bpmnElement"): s for s in plane.findall(di + "BPMNShape")}

	def box(element_id):
		drawn = shapes[element_id].find(dc + "Bounds")
		return [float(drawn.get(key)) for key in ("x", "y", "width", "height")]

	links = [(f["from"], f["to"]) for f in flows.values()]
	pending = list(added)
	while pending:
		node = next((n for n in pending if any(t == n["id"] and s in shapes for s, t in links)), pending[0])
		pending.remove(node)
		width, height = (
			(50, 50) if "Gateway" in node["type"] else (36, 36) if "Event" in node["type"] else (100, 80)
		)
		before = next((s for s, t in links if t == node["id"] and s in shapes), None)
		after = next((t for s, t in links if s == node["id"] and t in shapes), None)
		x, y, w, h = box(before or after or next(iter(shapes)))
		edge, middle, gap = x + w if before else x, y + h / 2, width + 60
		if before and after and sum(s == before for s, _ in links) > 1:
			middle = box(after)[1] + box(after)[3] / 2
		for shape in plane.findall(di + "BPMNShape"):
			drawn = shape.find(dc + "Bounds")
			if shape.get("isHorizontal") == "true":
				drawn.set("width", str(float(drawn.get("width")) + gap))
			elif float(drawn.get("x")) >= edge:
				drawn.set("x", str(float(drawn.get("x")) + gap))
		for point in plane.iter(way + "waypoint"):
			if float(point.get("x")) > edge:
				point.set("x", str(float(point.get("x")) + gap))
		left, top = edge + 30, middle - height / 2
		others = [box(i) for i, s in shapes.items() if s.get("isHorizontal") is None]
		while any(
			left < a + c and a < left + width and top < b + d and b < top + height for a, b, c, d in others
		):
			top += height + 30
		shape = ET.SubElement(plane, di + "BPMNShape", {"id": node["id"] + "_di", "bpmnElement": node["id"]})
		ET.SubElement(shape, dc + "Bounds", x=str(left), y=str(top), width=str(width), height=str(height))
		shapes[node["id"]] = shape
	edges = {e.get("bpmnElement"): e for e in plane.findall(di + "BPMNEdge")}
	for flow_id, flow in moved:
		if flow_id in edges:
			plane.remove(edges[flow_id])
		edge = ET.SubElement(plane, di + "BPMNEdge", {"id": flow_id + "_di", "bpmnElement": flow_id})
		sx, sy, sw, sh = box(flow["from"])
		tx, ty, tw, th = box(flow["to"])
		if tx >= sx + sw:
			mid, start, end = (sx + sw + tx) / 2, sy + sh / 2, ty + th / 2
			points = [(sx + sw, start), (mid, start), (mid, end), (tx, end)]
		else:
			under = max(sy + sh, ty + th) + 30
			points = [
				(sx + sw / 2, sy + sh),
				(sx + sw / 2, under),
				(tx + tw / 2, under),
				(tx + tw / 2, ty + th),
			]
		for px, py in points:
			ET.SubElement(edge, way + "waypoint", x=str(px), y=str(py))
