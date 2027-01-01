# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def add_notes(xml: str, notes: list) -> tuple:
	"""(xml with each {"on", "text"} note drawn above its step, one plain line per note)."""
	from xml.etree import ElementTree as ET

	said = []
	for note in notes:
		text, wanted = str(note.get("text") or "").strip(), str(note.get("on") or "").strip()
		root = ET.fromstring(xml.encode())
		names = {e.get("id"): e.get("name") or "" for e in root.iter() if e.get("id")}
		matches = (key for key, name in names.items() if wanted.lower() in (key.lower(), name.lower()))
		target = next(matches, None) if wanted else None
		if not text or (wanted and not target):
			said.append(
				frappe._("I did not add the note: give its text and the name of a step on the diagram.")
			)
			continue
		body = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
		key = next(f"Note_{i}" for i in range(1, len(names) + 2) if f"Note_{i}" not in names)
		x, y = _note_spot(root, target)
		element = (
			f'<bpmn:textAnnotation xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="{key}" '
			f'spiffworkflow:isStickyNote="true"><bpmn:text>{body}</bpmn:text></bpmn:textAnnotation>'
		)
		shape = (
			f'<bpmndi:BPMNShape id="{key}_di" bpmnElement="{key}">'
			f'<dc:Bounds x="{x:g}" y="{y:g}" width="160" height="80" /></bpmndi:BPMNShape>'
		)
		xml = _with_element(xml, element, shape)
		where = frappe._(' next to "{0}"').format(names[target] or wanted) if target else ""
		said.append(
			frappe._('I added a sticky note{0}: "{1}". It is a comment with no arrows.').format(where, text)
		)
	return xml, said


def _note_spot(root, target: str | None) -> tuple:
	"""Above the target's shape, moved further up until it covers no other shape."""
	containers = {e.get("id") for e in root.iter() if e.tag.endswith(("}participant", "}lane"))}
	boxes = {}
	for shape in root.iter("{http://www.omg.org/spec/BPMN/20100524/DI}BPMNShape"):
		bounds = shape.find("{http://www.omg.org/spec/DD/20100524/DC}Bounds")
		if bounds is not None and shape.get("bpmnElement") not in containers:
			boxes[shape.get("bpmnElement")] = [float(bounds.get(k)) for k in ("x", "y", "width", "height")]
	corner = [min((b[0] for b in boxes.values()), default=0), min((b[1] for b in boxes.values()), default=0)]
	x, y = boxes.get(target, corner)[:2]
	y -= 100
	while any(
		x < bx + bw and bx < x + 160 and y < by + bh and by < y + 80 for bx, by, bw, bh in boxes.values()
	):
		y -= 100
	return x, y


def keep_notes(before: str, after: str) -> str:
	"""after with every note of before that it lost, where it was, and its lines to what is still there."""
	import re

	if "textAnnotation" not in (before or "") or not after:
		return after
	for tag in ("textAnnotation", "association"):
		for match in re.finditer(rf"<(?P<p>(?:\w+:)?){tag}\b[^>]*?(?:/>|>.*?</(?P=p){tag}>)", before, re.S):
			key = re.search(r'\sid="([^"]*)"', match[0])[1]
			present = set(re.findall(r'\sid="([^"]+)"', after))
			ends = set(re.findall(r'\s(?:source|target)Ref="([^"]*)"', match[0]))
			if key not in present and ends <= present:
				shape = re.search(
					rf'<bpmndi:(BPMNShape|BPMNEdge)\b[^>]*\bbpmnElement="{re.escape(key)}"[^>]*>.*?</bpmndi:\1>',
					before,
					re.S,
				)
				after = _with_element(after, match[0], shape[0] if shape else "")
	return after


def _with_element(xml: str, element: str, shape: str) -> str:
	"""xml with element at the end of its first process and shape at the end of its drawing."""
	import re

	for prefix, uri in (
		("spiffworkflow", "http://spiffworkflow.org/bpmn/schema/1.0/core"),
		("dc", "http://www.omg.org/spec/DD/20100524/DC"),
	):
		used, declared = f"{prefix}:" in element + shape, f"xmlns:{prefix}=" in xml + element
		if used and not declared:
			xml = re.sub(r"<((?:\w+:)?definitions)\b", rf'<\1 xmlns:{prefix}="{uri}"', xml, count=1)
	xml = re.sub(r"</(?:\w+:)?process>", lambda end: element + end[0], xml, count=1)
	return xml.replace("</bpmndi:BPMNPlane>", shape + "</bpmndi:BPMNPlane>", 1)
