# Copyright (c) 2026, one-fm and contributors
"""Service Task serviceType="send_message": deliver a BPMN message to the running process of another document."""

import json

import frappe

from processa.processa_engine.runtime.common import log_task


def dispatch_send_message(instance, task, task_cfg: dict, bpmn_id: str) -> None:
	"""Render the target name and data rows against the task data, then deliver messageName to that document's process.

	A busy target keeps the message until it waits for it; no user permission on the target is checked."""
	from processa.processa_engine.triggers import start_queued_instance

	message_name = task_cfg.get("messageName", "")
	target_doctype = task_cfg.get("messageTargetDoctype", "")
	target_name = _render(task_cfg.get("messageTargetName", ""), task.data, instance).strip()
	if not target_name:
		raise ValueError(f"Send Message {bpmn_id}: the target name is empty.")

	payload = {
		row["key"]: _render(row.get("value", ""), task.data, instance)
		for row in json.loads(task_cfg.get("messagePayloadRows") or "[]")
		if row.get("key")
	}

	# Active sorts before Queued; the sending instance never targets itself mid-run.
	target = frappe.get_all(
		"BPMN Process Instance",
		filters={
			"context_doctype": target_doctype,
			"context_docname": target_name,
			"status": ["in", ["Queued", "Active"]],
			"name": ["!=", instance.name],
		},
		fields=["name", "status"],
		order_by="status asc",
		limit=1,
	)
	if not target:
		raise ValueError(f"Send Message {bpmn_id}: no running process for {target_doctype} {target_name}.")
	if target[0].status == "Queued":
		start_queued_instance(target[0].name)

	frappe.get_doc("BPMN Process Instance", target[0].name).receive_message(
		message_name, payload=payload, buffer=True
	)
	log_task(
		instance,
		task_id=bpmn_id,
		task_name=f"Message sent: {message_name} to {target_doctype} {target_name}",
		action="Message Sent",
		data=payload,
	)


def _render(value: str, data: dict, instance) -> str:
	"""A Jinja value rendered against the task data and the sending instance."""
	return frappe.render_template(value, {**data, "instance": instance})
