# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def canvas_note(xml: str) -> str:
	"""A line for the classifier naming everything labelled on the diagram, or empty when nothing is."""
	if not (xml or "").strip():
		return ""
	names = dict.fromkeys(name for _, name in element_names(xml).values() if name)
	if not names:
		return ""
	return "Everything named on the diagram now: " + ", ".join('"' + name + '"' for name in names) + "."
