# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def crossing_warning(before: str, after: str) -> str:
	"""A plain warning when after has more crossing lines than before, naming them; empty otherwise."""
	if "BPMNPlane" not in (before or "") or "BPMNPlane" not in (after or ""):
		return ""
	old, new = audit_layout(before), audit_layout(after)
	if new["crossings"] <= old["crossings"]:
		return ""
	names = list(dict.fromkeys(name for pair in new["crossingPairs"] for name in pair))
	return frappe._(
		"Check the drawing: this change leaves {0} crossing line(s) where there were {1}, around {2}."
	).format(new["crossings"], old["crossings"], ", ".join('"' + name + '"' for name in names[:6]))
