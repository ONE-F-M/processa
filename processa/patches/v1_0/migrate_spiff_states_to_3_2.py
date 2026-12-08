"""Move saved SpiffWorkflow specs and states from serializer format 1.4 to 1.5, the format SpiffWorkflow 3.2.0 reads.

In 1.5 an event-based gateway holds its branches' events and is the only task that waits; its branches stay MAYBE
until a message picks one. A state saved before the version key was written counts as 1.4. Only dicts still at
1.4 change, and each batch is committed, so a run that stops partway resumes where it stopped.
"""

import json
from importlib.metadata import version

import frappe
from frappe import _
from frappe.utils import create_batch
from packaging.version import Version

from processa.processa_engine.engine import TaskState

FROM_VERSION = "1.4"
TO_VERSION = "1.5"
UNFINISHED_STATUSES = ["Queued", "Active", "Errored", "Suspended"]
BATCH_SIZE = 200
NONE_EVENT_DEFINITION = {"description": "Default", "name": None, "typename": "NoneEventDefinition"}


def migrate_state(state: dict) -> bool:
	"""Rewrite one serialized workflow from 1.4 to 1.5 in place; return False when it is already past 1.4."""
	if state.get("serializer_version", FROM_VERSION) != FROM_VERSION:
		return False
	subprocess_specs = state.get("subprocess_specs") or {}
	for spec in [state["spec"], *subprocess_specs.values()]:
		_detach_branch_events(spec.get("task_specs") or {})
	_release_branches(state.get("tasks") or {}, state["spec"].get("task_specs") or {})
	for subprocess in (state.get("subprocesses") or {}).values():
		specs = (subprocess_specs.get(subprocess.get("spec")) or {}).get("task_specs") or {}
		_release_branches(subprocess.get("tasks") or {}, specs)
	state["serializer_version"] = TO_VERSION
	return True


def _detach_branch_events(task_specs: dict) -> None:
	for task_spec in task_specs.values():
		if task_spec.get("typename") != "EventBasedGateway":
			continue
		for name in task_spec.get("outputs") or []:
			if name in task_specs:
				task_specs[name]["event_definition"] = dict(NONE_EVENT_DEFINITION)


def _release_branches(tasks: dict, task_specs: dict) -> None:
	for task in tasks.values():
		parent = tasks.get(task.get("parent"))
		if not parent or task.get("state") != TaskState.WAITING:
			continue
		if (task_specs.get(parent.get("task_spec")) or {}).get("typename") == "EventBasedGateway":
			task["state"] = TaskState.MAYBE


def _migrate_field(doctype: str, name: str, fieldname: str, value: str | None) -> None:
	if not value:
		return
	state = json.loads(value)
	if migrate_state(state):
		frappe.db.set_value(doctype, name, fieldname, json.dumps(state), update_modified=False)


def _migrate_doctype(doctype: str, filters: dict, fieldname: str) -> None:
	names = frappe.get_all(doctype, filters=filters, pluck="name", order_by="name asc")
	for batch in create_batch(names, BATCH_SIZE):
		for row in frappe.get_all(doctype, filters={"name": ["in", batch]}, fields=["name", fieldname]):
			_migrate_field(doctype, row.name, fieldname, row.get(fieldname))
		frappe.db.commit()  # commit each batch so a run over every instance never holds one transaction


def execute():
	installed = version("spiffworkflow")
	if Version(installed) < Version("3.2"):
		frappe.throw(
			_(
				"SpiffWorkflow {0} is installed, but this migration writes the 3.2.0 format. "
				"Run bench setup requirements processa first."
			).format(installed)
		)
	_migrate_doctype("BPMN Process Model", {}, "serialized_spec")
	_migrate_doctype("BPMN Process Instance", {"status": ["in", UNFINISHED_STATUSES]}, "workflow_state")
