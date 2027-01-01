# ruff: noqa: F821 - import_script gives a library frappe; it has no imports at the top level.


def task_actions_note(xml: str) -> str:
	"""The buttons each user task has now, for the request to be read against."""
	import json
	from xml.etree import ElementTree as ET

	attribute = "{" + _ns()["spiffworkflow"] + "}taskActions"
	now = {
		e.get("id"): [row.get("action") for row in json.loads(e.get(attribute)) if isinstance(row, dict)]
		for e in ET.fromstring(xml).iter()
		if e.get(attribute)
	}
	if not now:
		return ""
	return "Action buttons now (set_actions takes the full list, so repeat those that stay): " + json.dumps(
		now
	)


def apply_task_actions(xml: str, operations: list) -> str:
	"""xml with the buttons of each set_actions operation written to its user task, keeping their flags."""
	import json
	from xml.etree import ElementTree as ET

	changes = [o for o in operations if o.get("op") == "set_actions"]
	if not changes:
		return xml
	register_namespaces()
	root = ET.fromstring(xml)
	by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
	attribute = "{" + _ns()["spiffworkflow"] + "}taskActions"
	for change in changes:
		element = by_id.get(change.get("id"))
		if element is None:
			continue
		old = [row for row in json.loads(element.get(attribute) or "[]") if isinstance(row, dict)]
		kept = {row.get("action"): row for row in old}
		names = [str(a).strip() for a in change["actions"] if str(a).strip()]
		rows = []
		for position, action in enumerate(names):
			# A renamed button takes the flags of the one in its place.
			replaced = (
				old[position] if position < len(old) and old[position].get("action") not in names else {}
			)
			row = dict(kept.get(action) or replaced)
			rows.append({**row, "action": action})
		element.set(attribute, json.dumps(rows, separators=(",", ":")))
	return ET.tostring(root, encoding="unicode", xml_declaration=True)
