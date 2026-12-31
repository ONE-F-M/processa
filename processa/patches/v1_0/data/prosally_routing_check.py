# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def routing_check(previous_xml: str, xml: str) -> tuple[str, list[str]]:
	"""The changed map made safer to run, and the routing problems the change leaves open."""
	import re
	from xml.etree import ElementTree as ET

	from processa.processa_engine.compiler.deploy_warnings import gateway_condition_gaps

	def gaps(text):
		return gateway_condition_gaps(ET.fromstring(text.strip().encode("utf-8"))) if text.strip() else []

	found = [gap for gap in gaps(xml) if gap not in gaps(previous_xml)]
	problems = []
	# A masked value saved as an assignee would send the work to nobody.
	masked = re.findall(r'="(\[[A-Z]+(?:_[A-Z]+)*_(?:\d+|REDACTED)\])"', xml)
	if masked:
		xml = re.sub(r'="\[[A-Z]+(?:_[A-Z]+)*_(?:\d+|REDACTED)\]"', '=""', xml)
		problems.append(
			frappe._("I left a step unassigned: I only had the hidden value {0}. Set who does it.").format(
				", ".join(dict.fromkeys(masked))
			)
		)
	names = {el.get("id"): el.get("name") or "" for el in ET.fromstring(xml.strip().encode("utf-8")).iter()}
	old_ids = set(re.findall(r'\bid="([^"]+)"', previous_xml))
	for elem_id, message in found:
		line = frappe._("{0}: {1}").format(names.get(elem_id) or frappe._("A decision"), message)
		if elem_id not in old_ids:
			xml, path = _default_last_path(xml, elem_id)
			if path is not None:
				line += " " + frappe._(
					"I made the path to {0} the default until a step or field sets it."
				).format(names.get(path) or frappe._("the next step"))
		problems.append(line)
	empty = [
		names.get(el.get("id")) or el.get("id")
		for el in ET.fromstring(xml.strip().encode("utf-8")).iter()
		if el.tag.endswith("}userTask")
		and el.get("id") not in old_ids
		and not any(key.split("}")[-1].startswith("assignee") and value for key, value in el.attrib.items())
	]
	if empty:
		problems.append(
			frappe._("Nobody is assigned to these new steps: {0}. Set who does each.").format(
				", ".join(empty)
			)
		)
	return xml, problems + _open_loops(previous_xml, xml, names)


def _default_last_path(xml: str, gateway: str) -> tuple[str, str | None]:
	"""xml with the last path of an exclusive gateway made its default, and that path's target; None if left alone."""
	import re

	tag = re.search(r'<(?:\w+:)?exclusiveGateway\b[^>]*?\bid="' + re.escape(gateway) + r'"[^>]*?(?=/?>)', xml)
	paths = [
		m.group(0)
		for m in re.finditer(r"<(?:\w+:)?sequenceFlow\b[^>]*?(?:/>|>.*?</(?:\w+:)?sequenceFlow>)", xml, re.S)
		if f'sourceRef="{gateway}"' in m.group(0)
	]
	if not tag or ' default="' in tag.group(0) or len(paths) < 2:
		return xml, None
	last = paths[-1]
	target = re.search(r'targetRef="([^"]+)"', last).group(1)
	path_id = re.search(r'\bid="([^"]+)"', last).group(1)
	bare = re.sub(
		r"\s*<(?:\w+:)?conditionExpression\b.*?</(?:\w+:)?conditionExpression>", "", last, flags=re.S
	)
	xml = xml.replace(last, bare)
	return xml.replace(tag.group(0), tag.group(0) + f' default="{path_id}"'), target


def _open_loops(previous_xml: str, xml: str, names: dict) -> list[str]:
	"""Each new path that returns to a decision without the step that decides it."""
	from xml.etree import ElementTree as ET

	def parse(text):
		return list(ET.fromstring(text.strip().encode("utf-8")).iter()) if text.strip() else []

	def flows(elements):
		return [
			(el.get("sourceRef"), el.get("targetRef"), el.findtext("{*}conditionExpression") or "")
			for el in elements
			if el.tag.endswith("}sequenceFlow")
		]

	elements = parse(xml)
	edges = flows(elements)
	old = {(source, target) for source, target, _condition in flows(parse(previous_xml))}
	kinds = {el.get("id"): el.tag.split("}")[-1] for el in elements}
	buttons = {el.get("id") for el in elements if any(key.endswith("taskActions") for key in el.attrib)}
	out = {}
	for source, target, _condition in edges:
		out.setdefault(source, []).append(target)

	def reaches(start):
		seen, todo = set(), [start]
		while todo:
			for target in out.get(todo.pop(), []):
				if target not in seen:
					seen.add(target)
					todo.append(target)
		return seen

	lines = []
	for source, entry, _condition in edges:
		if (source, entry) in old or not kinds.get(source, "").endswith("Task"):
			continue
		# A join only passes the path on; the decision is the first gateway that splits.
		gateway, passed = entry, set()
		while (
			kinds.get(gateway, "").endswith("Gateway")
			and len(out.get(gateway, [])) == 1
			and gateway not in passed
		):
			passed.add(gateway)
			gateway = out[gateway][0]
		if not kinds.get(gateway, "").endswith("Gateway") or len(out.get(gateway, [])) < 2:
			continue
		loop = reaches(entry)
		if source not in loop:
			continue
		# A user task's own buttons make the decision again.
		if source in buttons and any("action" in c for s, _t, c in edges if s == gateway):
			continue
		if any(t == entry and s not in loop for s, t, _c in edges):
			lines.append(
				frappe._(
					"{0} returns straight to {1}, and nothing in that loop makes the decision again."
				).format(names.get(source) or source, names.get(gateway) or frappe._("a decision"))
			)
	return lines
