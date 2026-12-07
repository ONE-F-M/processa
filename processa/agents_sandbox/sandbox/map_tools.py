"""Put a Sandbox Tool on the Testing Agent map's Tools box (the adHoc sub-process the agent picks its tools from).

A patch calls add_script_tool(xml, ...) with the map's stored XML and stores what it returns. The tool is added once: a map that already
has the tool, or that lacks the Tools box or the diagram plane (edited by hand), comes back as None and is left alone."""

import json
import re
from xml.sax.saxutils import escape

BOX = "sandbox_tools"
MAP_NAME = "Testing Agent v1"
_SHAPE = re.compile(r'<ns4:Bounds x="(-?[\d.]+)" y="(-?[\d.]+)" width="([\d.]+)" height="([\d.]+)"')
_BOX_SHAPE = re.compile(r'bpmnElement="sandbox_tools"[^>]*>\s*' + _SHAPE.pattern)
_WIDTH, _HEIGHT, _GAP = 150, 80, 10


def quoteattr(value):
	"""The value as a double-quoted XML attribute (the style the map is stored in)."""
	return '"' + escape(value, {'"': "&quot;"}) + '"'


def free_slot(xml):
	"""The first (x, y) inside the Tools box where a 150x80 tool shape overlaps no other shape, or None."""
	box = _BOX_SHAPE.search(xml)
	if not box:
		return None
	bx, by, bw, bh = (float(v) for v in box.groups())
	taken = [t for t in (tuple(float(v) for v in m.groups()) for m in _SHAPE.finditer(xml)) if t != (bx, by, bw, bh)]
	for y in range(int(by) + 60, int(by + bh) - _HEIGHT, 10):
		for x in range(int(bx) + 20, int(bx + bw) - _WIDTH, 10):
			if all(x + _WIDTH + _GAP <= tx or tx + tw + _GAP <= x or y + _HEIGHT + _GAP <= ty or ty + th + _GAP <= y for tx, ty, tw, th in taken):
				return x, y
	return None


def _grow_box(xml):
	"""The map XML with the Tools box one row taller, or unchanged when the box shape is not there."""
	return _BOX_SHAPE.sub(
		lambda m: m.group(0).replace(f'height="{m.group(4)}"', f'height="{int(float(m.group(4))) + _HEIGHT + _GAP + 10}"'), xml, count=1
	)


def add_script_tool(xml, tool_id, name, script, description, properties, required=()):
	"""The map XML with a scriptTask tool (running Server Script `script`) and its diagram shape added to the Tools box.

	None when xml is empty, the tool is already there, the Tools box or the diagram plane is missing, or no free spot is left."""
	if not xml or f'id="{tool_id}"' in xml or f'id="{BOX}"' not in xml or xml.count("</bpmndi:BPMNPlane>") != 1:
		return None
	slot = free_slot(xml)
	if not slot:  # the box is full: make it taller by one row and place the tool there
		xml = _grow_box(xml)
		slot = free_slot(xml)
	start = xml.find(f'<adHocSubProcess id="{BOX}"')
	end = xml.find("</adHocSubProcess>", start)
	if not slot or start < 0 or end < 0:
		return None
	params = json.dumps({"properties": properties, "required": list(required)})
	task = (
		f"<scriptTask id={quoteattr(tool_id)} name={quoteattr(name)} ns1:serverScript={quoteattr(script)} "
		f'ns1:scriptType="Server Script" ns1:scriptName={quoteattr(script)} ns1:aiToolParams={quoteattr(params)}>\n'
		f"        <documentation>{escape(description)}</documentation>\n"
		f"        <script>{escape(script)}</script>\n"
		"      </scriptTask>\n    "
	)
	shape = (
		f'<bpmndi:BPMNShape id="BPMNShape_{tool_id}" bpmnElement="{tool_id}">\n'
		f'        <ns4:Bounds x="{slot[0]}" y="{slot[1]}" width="{_WIDTH}" height="{_HEIGHT}"/>\n      </bpmndi:BPMNShape>\n    '
	)
	xml = xml[:end] + task + xml[end:]
	return xml.replace("</bpmndi:BPMNPlane>", shape + "</bpmndi:BPMNPlane>")
