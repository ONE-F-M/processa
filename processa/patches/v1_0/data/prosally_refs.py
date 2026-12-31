# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def _resolve_refs(ir: dict, operation) -> str:
	"""Point operation at the elements its names mean; a plain line when one is not on the diagram."""
	if not isinstance(operation, dict):
		return ""
	verb = str(operation.get("op") or "")
	# An add names its own new id, so only the elements it joins are looked up.
	keys = ("from", "to", "on") if verb.startswith("add") else ("id", "from", "to")
	rows = [row for group in ("nodes", "lanes", "flows") for row in ir.get(group) or []]
	for key in keys:
		wanted = operation.get(key)
		if not wanted or any(row["id"] == wanted for row in rows):
			continue
		named = [row for row in rows if _plain(row.get("name")) == _plain(wanted)]
		if len(named) != 1:
			return _not_on_diagram(verb, str(wanted), rows)
		operation[key] = named[0]["id"]
	return ""


def _plain(text) -> str:
	import re

	return " ".join(re.findall(r"[a-z]+|\d+", str(text or "").lower()))


def _not_on_diagram(verb: str, wanted: str, rows: list) -> str:
	import difflib

	# An id such as flow_task_update_dashboard_end_4 is read back as the words in it.
	skip = {"flow", "task", "step", "gateway", "gw", "lane", "sf", "start", "end", "the"}
	words = [w for w in _plain(wanted).split() if w not in skip and not w.isdigit()]
	# A name the person typed is quoted as typed.
	said = wanted.strip() if " " in wanted.strip() else " ".join(words) or _plain(wanted)
	scores = {}
	for name in dict.fromkeys(row["name"] for row in rows if row.get("name")):
		shared = len(set(words) & set(_plain(name).split()))
		likeness = difflib.SequenceMatcher(None, _plain(said), _plain(name)).ratio()
		if shared or likeness > 0.6:
			scores[name] = shared + likeness
	close = sorted(scores, key=scores.get, reverse=True)[:3]
	action = verb if verb in ("remove", "rename", "move") else "change"
	line = frappe._('I did not {0} "{1}": nothing on the diagram has that name.').format(action, said)
	if not close:
		return line + " " + frappe._("Tell me its name as the diagram shows it.")
	return (
		line
		+ " "
		+ frappe._('The closest are {0}. To finish it, say for example: {1} "{2}".').format(
			", ".join('"' + name + '"' for name in close), action, close[0]
		)
	)
