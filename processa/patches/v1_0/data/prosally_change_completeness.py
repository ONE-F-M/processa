# ruff: noqa: F821 - these are added to a library that defines the helpers they call.


def checked_reply(response: str, previous_xml: str, xml: str, links_checked: bool, asked: str = "") -> str:
	"""The reply with what the change left unconnected first, then where new branches start and what was not checked."""
	loose = [line for line in _loose_ends(xml) if line not in _loose_ends(previous_xml)]
	loose += _unused_names(previous_xml, xml, asked)
	if loose:
		response = frappe._("This change is not complete:") + "\n- " + "\n- ".join(loose) + "\n\n" + response
	notes = _branch_starts(previous_xml, xml)
	if not links_checked:
		notes.append(
			frappe._(
				"I cannot tell which saved map is open, so I did not check links to other maps. Save the map to have them checked."
			)
		)
	return "\n\n".join([response, *notes])


def _unused_names(previous_xml: str, xml: str, asked: str) -> list[str]:
	"""Names the request says to use that nothing on the map carries; a named path has to be a changed one."""
	import re

	before, after = element_names(previous_xml), element_names(xml)
	anywhere = {name.strip().lower() for _, name in after.values() if name}
	paths = {
		n.strip().lower() for i, (k, n) in after.items() if k == "sequenceFlow" and before.get(i) != (k, n)
	}
	pattern = r"(path|branch|arrow)?\s*\b(?:called|named|labell?ed)\s+['\"\u2018\u201c](.+?)['\"\u2019\u201d]"
	return [
		frappe._("You asked for the name {0}, and the change does not use it.").format(quoted(name))
		for path, name in dict.fromkeys(re.findall(pattern, asked or "", re.I))
		if name.strip().lower() not in (paths if path else anywhere)
	]


def _loose_ends(xml: str) -> list[str]:
	"""Each step, decision or event with no path into it or out of it."""
	nodes, flows = _graph(xml)
	sources, targets = {f[0] for f in flows}, {f[1] for f in flows}
	lines = []
	for elem_id, (kind, name) in nodes.items():
		label = _element_label(kind, name or elem_id)
		if kind not in ("startEvent", "boundaryEvent") and elem_id not in targets:
			lines.append(frappe._("{0} has no path into it.").format(label))
		if kind != "endEvent" and elem_id not in sources:
			lines.append(frappe._("{0} has no path out of it.").format(label))
	labels = [(source, name) for source, _, name in flows if name and source in nodes]
	lines += [
		frappe._("{0} has two paths called {1}.").format(
			_element_label(nodes[source][0], nodes[source][1] or source), quoted(name)
		)
		for source, name in dict.fromkeys(labels)
		if labels.count((source, name)) > 1 and nodes[source][0].endswith("Gateway")
	]
	return lines


def _branch_starts(previous_xml: str, xml: str) -> list[str]:
	"""Where each new named path out of a decision starts."""
	nodes, flows = _graph(xml)
	old = set(_graph(previous_xml)[1])
	return [
		frappe._("The new branch {0} starts at {1}.").format(
			quoted(name), _element_label(nodes[source][0], nodes[source][1] or source)
		)
		for source, target, name in flows
		if name
		and (source, target, name) not in old
		and source in nodes
		and nodes[source][0].endswith("Gateway")
	]


def _graph(xml: str) -> tuple[dict, list]:
	"""The flow nodes of xml by id, and its sequence flows as (source, target, name)."""
	import re

	names = element_names(xml)
	# An event sub-process is started by its own event, not by a path.
	by_event = set(
		re.findall(r'<(?:\w+:)?subProcess\b[^>]*?\bid="([^"]+)"[^>]*?triggeredByEvent="true"', xml)
	)
	nodes = {
		i: (kind, name)
		for i, (kind, name) in names.items()
		if (kind.endswith(("Task", "Gateway", "Event")) or kind in ("task", "subProcess", "callActivity"))
		and i not in by_event
	}
	flows = [(*ends, names.get(i, ("", ""))[1]) for i, ends in _flow_facts(xml)[0].items()]
	return nodes, flows
