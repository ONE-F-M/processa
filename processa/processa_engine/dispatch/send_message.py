# Copyright (c) 2026, one-fm and contributors
"""Service Task serviceType="send_message": deliver a BPMN message to the running process of another document."""

import json

import frappe

from processa.processa_engine import engine as bpmn_engine
from processa.processa_engine.runtime.common import load_json, log_task


def dispatch_send_message(instance, task, task_cfg: dict, bpmn_id: str) -> None:
	"""Render the target name and data rows against the task data, then deliver messageName to that document's process.

	A busy target keeps the message until it waits for it; no user permission on the target is checked."""
	from processa.processa_engine.triggers import start_queued_instance

	message_name = task_cfg.get("messageName", "")
	target_doctype = task_cfg.get("messageTargetDoctype", "")
	target_name = _render(task_cfg.get("messageTargetName", ""), task.data, instance).strip()
	if not target_name:
		raise ValueError(f"Send Message {bpmn_id}: the target name is empty.")

	try:
		rows = json.loads(task_cfg.get("messagePayloadRows") or "[]")
	except json.JSONDecodeError as e:
		raise ValueError(f"Send Message {bpmn_id}: the data rows are not valid JSON.") from e
	payload = {
		row["key"]: _render(row.get("value", ""), task.data, instance) for row in rows if row.get("key")
	}

	# Active sorts before Queued; the sending instance never targets itself mid-run.
	running = frappe.get_all(
		"BPMN Process Instance",
		filters={
			"context_doctype": target_doctype,
			"context_docname": target_name,
			"status": ["in", ["Queued", "Active"]],
			"name": ["!=", instance.name],
		},
		fields=["name", "status", "process_model"],
		order_by="status asc",
	)
	target = next((row for row in running if _map_waits_for(row.process_model, message_name)), None)
	if not target:
		raise ValueError(f"Send Message {bpmn_id}: no running process for {target_doctype} {target_name}.")
	if target.status == "Queued":
		start_queued_instance(target.name)

	frappe.get_doc("BPMN Process Instance", target.name).receive_message(
		message_name, payload=payload, buffer=True
	)
	log_task(
		instance,
		task_id=bpmn_id,
		task_name=f"Message sent: {message_name} to {target_doctype} {target_name}",
		action="Message Sent",
		data=payload,
	)


def _map_waits_for(model_name: str, message_name: str) -> bool:
	"""Whether the compiled map of a running instance has a catch event or receive task for the message."""
	spec = load_json(frappe.db.get_value("BPMN Process Model", model_name, "serialized_spec"))
	return bool(spec) and bpmn_engine.declares_message(bpmn_engine.create_workflow(spec, {}), message_name)


def _render(value: str, data: dict, instance) -> str:
	"""A Jinja value rendered against the task data and the sending instance."""
	# The template is the map's own attribute; task data goes in only as variables, in Frappe's sandbox.
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti
	return frappe.render_template(value, {**data, "instance": instance})
