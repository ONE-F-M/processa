# Copyright (c) 2026, one-fm and contributors
"""BPMN messages: deliver one to the wait that catches it, or buffer it when the diagram expects it later."""

import json

import frappe
from frappe import _

from processa.processa_engine import engine as bpmn_engine
from processa.processa_engine.assignment import split_users
from processa.processa_engine.runtime.active_tasks import get_active_tasks_summary, persist_workflow
from processa.processa_engine.runtime.common import log_task, restore_instance_workflow
from processa.processa_engine.runtime.engine_loop import (
	BUFFERED_MESSAGES_KEPT,
	live_buffered_messages,
	run_engine,
)
from processa.processa_engine.runtime.failures import fail_runtime


def receive_message(instance, message_name: str, payload: dict | None = None, buffer: bool = False) -> list:
	"""Deliver a named BPMN message, merge its payload into the catching task's data and run on; returns the waiting tasks.
	An uncaught message is buffered or ignored: instance.flags.bpmn_message_caught is False and
	instance.flags.bpmn_message_buffered says whether it is kept. buffer=True hands any declared message
	to deliver_kept_message, which waits for the instance row lock instead of the caller.
	Throws on a Completed, Cancelled or Suspended instance, a missing workflow state or an empty message name."""
	if instance.status in ("Completed", "Cancelled", "Suspended"):
		frappe.throw(
			_('Instance "{0}" is already {1} and cannot receive messages.').format(
				instance.name, instance.status
			)
		)

	if not instance.workflow_state:
		frappe.throw(_("Workflow state is missing. The instance may be corrupted."))

	if not message_name:
		frappe.throw(_("message_name is required."))

	wf = restore_instance_workflow(instance)

	prev_assigned = set()
	for row in instance.active_tasks:
		if row.status == "Waiting" and row.assigned_user:
			prev_assigned.update(split_users(row.assigned_user))

	caught = bpmn_engine.send_message(wf, message_name, payload=payload)
	instance.flags.bpmn_message_caught = bool(caught)
	instance.flags.bpmn_message_buffered = False

	if not caught:
		instance.flags.bpmn_message_buffered = (
			queue_kept_message(instance, wf, message_name, payload)
			if buffer
			else buffer_message(instance, wf, message_name, payload)
		)
		frappe.logger("processa").debug(
			f'No task in instance "{instance.name}" is waiting for message "{message_name}".'
		)
		return get_active_tasks_summary(instance)

	log_task(
		instance,
		task_id="",
		task_name=f"Message: {message_name}",
		action="Message Received",
		data=payload,
	)

	previous_flag = frappe.flags.bpmn_engine_action
	frappe.flags.bpmn_engine_action = True
	try:
		run_engine(instance, wf)
	except Exception:
		fail_runtime(instance, phase="receive_message")
	finally:
		frappe.flags.bpmn_engine_action = previous_flag

	persist_workflow(instance, wf, prev_assigned)
	return get_active_tasks_summary(instance)


def buffer_message(instance, wf, message_name: str, payload: dict | None, buffer: bool = False) -> bool:
	"""Keep an uncaught message the diagram declares, when the caller asks or its name is buffered.

	True when it is kept, also when the same message and payload already are."""
	if not (
		(buffer or message_name.startswith(bpmn_engine.BUFFERED_MESSAGE_PREFIXES))
		and bpmn_engine.declares_message(wf, message_name)
	):
		return False
	kept = live_buffered_messages(instance)
	entry = {"name": message_name, "payload": payload or {}, "received_at": frappe.utils.now()}
	if any(m["name"] == message_name and m["payload"] == entry["payload"] for m in kept):
		return True
	kept = [*kept, entry][-BUFFERED_MESSAGES_KEPT:]
	instance.db_set("buffered_messages", json.dumps(kept), update_modified=False)
	return True


def queue_kept_message(instance, wf, message_name: str, payload: dict | None) -> bool:
	"""Hand a declared message to deliver_kept_message after commit; True when it is handed over.

	A running AI turn holds the instance row lock, so the caller must not write the row itself."""
	if not bpmn_engine.declares_message(wf, message_name):
		return False
	frappe.enqueue(
		"processa.processa_engine.runtime.messages.deliver_kept_message",
		queue="short",
		enqueue_after_commit=True,
		instance_name=instance.name,
		message_name=message_name,
		payload=payload,
		run_as_user=frappe.session.user,
	)
	return True


def deliver_kept_message(
	instance_name: str, message_name: str, payload: dict | None = None, run_as_user: str | None = None
):
	"""Job: with the instance row locked, deliver the message, or keep it until the instance waits for it."""
	if run_as_user and run_as_user != frappe.session.user:
		frappe.set_user(run_as_user)
	instance = frappe.get_doc("BPMN Process Instance", instance_name, for_update=True)
	if instance.status in ("Completed", "Cancelled", "Suspended"):
		return
	receive_message(instance, message_name, payload)
	if not instance.flags.bpmn_message_caught:
		buffer_message(instance, restore_instance_workflow(instance), message_name, payload, buffer=True)
