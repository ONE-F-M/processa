# ruff: noqa: F821 - these are added to a library that defines the helpers they call.


def kept_note(previous_xml: str, xml: str) -> str:
	"""Whether the edit kept every element and setting, and if not, what it dropped and what it kept."""
	from collections import Counter

	before, after = element_names(previous_xml), element_names(xml)
	old, new = _settings(previous_xml), _settings(xml)
	shapes = {i: v for i, v in before.items() if v[0] not in _not_shapes() and v[0] != "sequenceFlow"}
	removed = [_element_label(k, n or i) for i, (k, n) in shapes.items() if i not in after]
	paths = [Counter(n for k, n in side.values() if k == "sequenceFlow" and n) for side in (before, after)]
	removed += [_element_label("sequenceFlow", n) for n in (paths[0] - paths[1]).elements()]
	lost = [i for i in shapes if i in after and set(old.get(i) or []) - set(new.get(i) or {})]
	if not removed and not lost:
		return frappe._("All existing configurations have been preserved.")
	parts = []
	if removed:
		parts.append(frappe._("removed {0}").format(", ".join(removed)))
	if lost:
		parts.append(
			frappe._("dropped settings of {0}").format(", ".join(_element_label(*before[i]) for i in lost))
		)
	note = frappe._("Not everything was kept: {0}.").format("; ".join(parts))
	kept = [_element_label(*before[i]) for i in shapes if i in after and old.get(i) and i not in lost]
	if kept:
		names = list(dict.fromkeys(kept))
		more = frappe._(" and {0} more").format(len(kept) - 5) if len(kept) > 5 else ""
		note += " " + frappe._("Settings were kept on {0}{1}.").format(", ".join(names[:5]), more)
	links = sum(1 for i, v in before.items() if v[0] == "sequenceFlow" and i in after)
	return note + " " + frappe._("Links kept: {0}.").format(links)


def explain_changes(changes: str, previous_xml: str, text: str) -> str:
	"""The change list without non-shape items, with a reason on each removal and change."""
	import re

	hidden = [n or i for i, (k, n) in element_names(previous_xml).items() if k in _not_shapes()]
	starts = tuple(
		"- " + s.split("{0}")[0] for s in (frappe._("Removed {0}."), frappe._("Changed {0} to {1}."))
	)
	lines = []
	for line in changes.split("\n"):
		if line.startswith("- ") and any(name in line for name in hidden):
			continue
		if line.startswith(starts):
			name = re.search(r'["\u201c](.*?)["\u201d]', line)
			if name and _named_in(name.group(1), text):
				line += " " + frappe._("Reason: your request names it.")
			else:
				line += " " + frappe._(
					"Reason: it changed with the rest of this edit, not by name, so check it."
				)
		lines.append(line)
	return "\n".join(lines)


def parallel_beside(previous_xml: str, xml: str, text: str) -> list[str]:
	"""Parallel splits and second copies of existing steps that the request did not ask for."""
	import re

	before, after = element_names(previous_xml), element_names(xml)
	added = {i: v for i, v in after.items() if i not in before}
	problems = []
	if not re.search(r"parallel|same time|simultaneous|concurrent", text or "", re.I):
		if any(kind == "parallelGateway" for kind, _ in added.values()):
			problems.append(
				frappe._("The change runs steps side by side, which the request did not ask for.")
			)
	existing = {n.strip().lower() for i, (k, n) in before.items() if i in after and n and k.endswith("Task")}
	problems += [
		frappe._("The change adds {0}, and the map already has one.").format(_element_label(kind, name))
		for kind, name in added.values()
		if kind != "sequenceFlow" and (name or "").strip().lower() in existing
	]
	return list(dict.fromkeys(problems))


def limit_note(text: str) -> str:
	"""What the request asks for that ProsAlly cannot create, and who can; "" when nothing."""
	import re

	asked = re.search(
		r"\b(?:create|add|set ?up|make|generate|build)\b[^.]{0,60}?\b(workflow record|frappe workflow|doctype|custom field)",
		text or "",
		re.I,
	)
	if not asked:
		return ""
	words = {"doctype": "a DocType", "custom field": "a custom field"}
	thing = words.get(asked.group(1).lower(), "a Frappe Workflow record")
	return "\n\n" + frappe._(
		"I cannot create {0}: I only change the process map. A System Manager can create it in Frappe."
	).format(thing)


def _not_shapes() -> tuple:
	return ("message", "signal", "error", "escalation", "laneSet")
