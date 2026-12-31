# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def _set_duration(ir: dict, operation: dict) -> str:
	import re

	node = _by_id(ir["nodes"], operation.get("id"))
	duration = str(operation.get("duration") or "").strip().upper()
	if not node or "duration" not in node:
		return frappe._("only a timer on the diagram has a duration")
	if not re.fullmatch(r"P(?=\w)(\d+[YMWD])*(T(\d+[HMS])+)?", duration):
		return frappe._("the timer needs a duration, such as P30D")
	node["duration"] = duration
	return ""
