"""Signing for a flagged task action: the signing map does the work and the popup only reads it."""

import base64
import json

import frappe
from frappe import _

from processa.processa_engine.instances import starting, task_actions
from processa.processa_engine.runtime import active_tasks as runtime_tasks
from processa.processa_engine.timers import refresh_timer_tasks

SIGNING_MODEL = "DSS End to End Signing"


def start_signing(instance_name: str, task_id: str, action: str) -> dict:
	"""Starts the signing map for one flagged action the caller may complete, and returns its state."""
	instance = frappe.get_doc("BPMN Process Instance", instance_name)
	row = next((r for r in instance.active_tasks if r.task_id == task_id and r.status == "Waiting"), None)
	if not row:
		frappe.throw(_("This task is no longer waiting."))
	reason = task_actions.task_authorization(instance, row, frappe.session.user)[0]
	if reason:
		frappe.throw(reason, frappe.PermissionError)
	details = runtime_tasks.parse_task_actions_json(row.task_actions or "")
	if not any(
		d.get("action") == action and str(d.get("requireDigitalSignature", "")).lower() == "true"
		for d in details
	):
		frappe.throw(_("{0} does not need a digital signature.").format(action))

	data = {"parent_instance": instance_name, "parent_task_id": task_id, "signing_action": action}
	run = starting.start_process(
		SIGNING_MODEL, instance.context_doctype, instance.context_docname, json.dumps(data)
	)
	return signing_state(run["instance"])


def signing_state(run: str) -> dict:
	"""Where the caller's own signing run stands, after running any timer that is due."""
	owner = frappe.db.get_value("BPMN Process Instance", run, ["process_model", "initiated_by"], as_dict=True)
	if not owner or owner.process_model != SIGNING_MODEL or owner.initiated_by != frappe.session.user:
		frappe.throw(_("Signing request not found."), frappe.PermissionError)

	refresh_timer_tasks(run)
	instance = frappe.get_doc("BPMN Process Instance", run)
	data = _run_variables(instance)
	consent = next(
		(r.task_id for r in instance.active_tasks if r.status == "Waiting" and r.task_actions), None
	)
	state = {
		"run": run,
		"status": instance.status,
		"consent_task": consent,
		"message": data.get("message"),
		"result": data.get("signature_status"),
	}
	if consent:
		content = frappe.get_last_doc(
			"File", {"attached_to_doctype": instance.doctype, "attached_to_name": run}
		).get_content()
		state["pdf"] = base64.b64encode(content if isinstance(content, bytes) else content.encode()).decode()
	return state


def _run_variables(instance) -> dict:
	"""The run's variables: the stored state keeps each task's changes, so they are applied in order."""
	tasks = (frappe.parse_json(instance.workflow_state) or {}).get("tasks") or {}
	variables = {}
	for task in sorted(tasks.values(), key=lambda task: task.get("last_state_change") or 0):
		variables.update(task.get("data") or {})
		variables.update((task.get("delta") or {}).get("updates") or {})
	return variables
