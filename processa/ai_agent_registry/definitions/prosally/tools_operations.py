# Copyright (c) 2026, one-fm and contributors
"""ProsAlly's map edits: operations applied to a map's IR, and the single edits it makes on the XML."""


from frappe import _

from processa.ai_agent_registry.definitions.prosally.helpers import (
	IR_NODE_TYPES,
)


def _add(ir: dict, operation: dict) -> str:
	kind, new_id = operation.get("type"), operation.get("id")
	if not new_id:
		return _("the new element needs an id that is not used yet")
	if _element(ir, new_id):
		return _("the new element needs an id that is not used yet")
	if kind == "sequenceFlow":
		ends = _ends_problem(ir, operation.get("from"), operation.get("to"))
		if ends:
			return ends
		flow = {"id": new_id, "from": operation["from"], "to": operation["to"]}
		flow.update({key: operation[key] for key in ("name", "condition", "default") if operation.get(key)})
		ir["flows"].append(flow)
	elif kind == "lane":
		if not ir["lanes"]:
			return _("the diagram has no lanes, so a lane cannot be added to it")
		ir["lanes"].append({"id": new_id, "name": operation.get("name") or new_id})
	elif kind in IR_NODE_TYPES:
		lane = _lane_problem(ir, operation.get("lane"))
		if lane:
			return lane
		node = {"id": new_id, "name": operation.get("name") or "", "type": kind}
		if operation.get("lane"):
			node["lane"] = operation["lane"]
		ir["nodes"].append(node)
	else:
		return _("{0} is not a kind of element the diagram can hold").format(kind)
	return ""


def _ends_problem(ir: dict, source: str | None, target: str | None) -> str:
	for end in (source, target):
		if not _by_id(ir["nodes"], end):
			return _("an arrow can only join steps on the diagram, and {0} is not one").format(end)
	return ""


def _lane_problem(ir: dict, lane: str | None) -> str:
	if ir["lanes"] and not _by_id(ir["lanes"], lane):
		return _("a new step needs one of the diagram's lanes: {0}").format(
			", ".join(lane["id"] for lane in ir["lanes"])
		)
	if lane and not ir["lanes"]:
		return _("the diagram has no lanes, so the step cannot go in one")
	return ""


def _element(ir: dict, element_id: str | None) -> dict | None:
	return (
		_by_id(ir["nodes"], element_id) or _by_id(ir["flows"], element_id) or _by_id(ir["lanes"], element_id)
	)


def _by_id(items: list, element_id: str | None) -> dict | None:
	return next((item for item in items if element_id and item.get("id") == element_id), None)


