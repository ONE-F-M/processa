# Copyright (c) 2026, one-fm and contributors
"""The start_events table of a process model, and the trigger settings of the start events in its diagram."""

import frappe
from lxml import etree

_BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
_SPIFF_NS = "http://spiffworkflow.org/bpmn/schema/1.0/core"


def populate_start_events(model, bpmn_xml: str) -> None:
	"""Rebuild the model's start_events table from the start events in the XML; the caller saves the model."""
	import xml.etree.ElementTree as _ET

	BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
	SPIFF_NS = "http://spiffworkflow.org/bpmn/schema/1.0/core"

	last_started = {row.bpmn_element_id: row.last_started_at for row in (model.start_events or [])}
	model.start_events = []

	if not bpmn_xml or not bpmn_xml.strip():
		return

	try:
		root = _ET.fromstring(bpmn_xml.strip().encode("utf-8") if isinstance(bpmn_xml, str) else bpmn_xml)
	except Exception:
		frappe.log_error(
			title="BPMN: Failed to parse XML for start events",
			message=frappe.get_traceback(),
		)
		return

	for start_event in root.iter(f"{{{BPMN_NS}}}startEvent"):
		bpmn_id = start_event.get("id", "")

		event_type = "None"
		cron_expr = ""

		cond_def = start_event.find(f"{{{BPMN_NS}}}conditionalEventDefinition")
		timer_def = start_event.find(f"{{{BPMN_NS}}}timerEventDefinition")
		signal_def = start_event.find(f"{{{BPMN_NS}}}signalEventDefinition")

		if cond_def is not None:
			event_type = "Conditional"
		elif timer_def is not None:
			event_type = "Timer"
			cron_expr = timer_def.get(f"{{{SPIFF_NS}}}cronExpression", "")
			if not cron_expr:
				cycle = timer_def.find(f"{{{BPMN_NS}}}timeCycle")
				if cycle is not None and cycle.text:
					cron_expr = cycle.text.strip()
		elif signal_def is not None:
			event_type = "Signal"

		workflow_state = start_event.get(f"{{{SPIFF_NS}}}triggerWorkflowState", "")
		trigger_doctype = start_event.get(f"{{{SPIFF_NS}}}triggerDoctype", "")
		trigger_type_attr = start_event.get(f"{{{SPIFF_NS}}}triggerType", "")

		if cond_def is not None and not workflow_state:
			workflow_state = cond_def.get(f"{{{SPIFF_NS}}}triggerWorkflowState", "")
		if cond_def is not None and not trigger_doctype:
			trigger_doctype = cond_def.get(f"{{{SPIFF_NS}}}triggerDoctype", "")
		if cond_def is not None and not trigger_type_attr:
			trigger_type_attr = cond_def.get(f"{{{SPIFF_NS}}}triggerType", "")

		trigger_event = trigger_type_attr or model.trigger_event or ""

		trigger_type = "API"
		if trigger_doctype:
			trigger_type = "DocType Event"
		elif cron_expr:
			trigger_type = "Scheduler Event"

		model.append(
			"start_events",
			{
				"event_type": event_type,
				"bpmn_element_id": bpmn_id,
				"trigger_type": trigger_type,
				"trigger_doctype": trigger_doctype,
				"trigger_event": trigger_event,
				"workflow_state_condition": workflow_state,
				"cron_expression": cron_expr,
				"last_started_at": last_started.get(bpmn_id),
			},
		)


def parse_bpmn_root(bpmn_xml: str | None):
	"""Parse BPMN XML into its root element, or None when it is empty or malformed."""
	if not bpmn_xml or not bpmn_xml.strip():
		return None
	try:
		return etree.fromstring(bpmn_xml.strip().encode("utf-8"))
	except etree.XMLSyntaxError:
		return None


def top_level_start_events(root, process_id: str) -> list[dict]:
	"""The top-level start events of the compiled process in diagram order, each with its own trigger settings.

	Start events inside a sub-process or in another pool are left out."""
	if root is None:
		return []
	events = []
	for process in root.iterfind(f"{{{_BPMN_NS}}}process"):
		if process.get("id") != process_id:
			continue
		for start in process.iterfind(f"{{{_BPMN_NS}}}startEvent"):
			ced = start.find(f"{{{_BPMN_NS}}}conditionalEventDefinition")
			cond = ced.find(f"{{{_BPMN_NS}}}condition") if ced is not None else None
			condition = (cond.text or "").strip() if cond is not None else ""
			field_name = _start_attr(start, ced, "triggerFieldName")
			field_value = _start_attr(start, ced, "triggerFieldValue") or ""
			events.append(
				{
					"id": start.get("id"),
					"trigger_doctype": _start_attr(start, ced, "triggerDoctype"),
					"trigger_event": _start_attr(start, ced, "triggerType"),
					"workflow_state": _start_attr(start, ced, "triggerWorkflowState"),
					"field_condition": (field_name, field_value) if field_name else None,
					"condition": condition or None,
				}
			)
	return events


def _start_attr(start, ced, attr: str) -> str | None:
	"""A spiffworkflow attribute of the start event, else of its conditionalEventDefinition."""
	value = start.get(f"{{{_SPIFF_NS}}}{attr}")
	if not value and ced is not None:
		value = ced.get(f"{{{_SPIFF_NS}}}{attr}")
	return value or None


def first_start_triggers(root) -> dict:
	"""The first workflow state, field filter and start condition anywhere in the map."""
	result = {"workflow_state": None, "field_condition": None, "conditional_start": None}
	if root is None:
		return result

	state_key = f"{{{_SPIFF_NS}}}triggerWorkflowState"
	for start in root.iter(f"{{{_BPMN_NS}}}startEvent"):
		state = start.get(state_key)
		if state:
			result["workflow_state"] = state
			break

	fn_key = f"{{{_SPIFF_NS}}}triggerFieldName"
	fv_key = f"{{{_SPIFF_NS}}}triggerFieldValue"
	for el in root.iter():
		field_name = el.get(fn_key)
		if field_name:
			result["field_condition"] = (field_name, el.get(fv_key) or "")
			break

	for start in root.iter(f"{{{_BPMN_NS}}}startEvent"):
		ced = start.find(f"{{{_BPMN_NS}}}conditionalEventDefinition")
		if ced is None:
			continue
		cond = ced.find(f"{{{_BPMN_NS}}}condition")
		if cond is not None and cond.text and cond.text.strip():
			result["conditional_start"] = cond.text.strip()
			break

	return result
