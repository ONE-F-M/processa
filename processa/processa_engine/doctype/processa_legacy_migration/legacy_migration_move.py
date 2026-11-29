# Copyright (c) 2026, one-fm and contributors
"""Move one record to the new map: a new instance from the replay, history and ToDos moved, old retired."""

import json
import re
from typing import TYPE_CHECKING
from uuid import UUID

import frappe
from frappe import _
from frappe.utils import now_datetime
from rq.timeouts import JobTimeoutException

from processa.processa_engine import engine as bpmn_engine
from processa.processa_engine.assignment import remove_frappe_assignment, resolve_assignment, split_users
from processa.processa_engine.audit import apply_bpmn_workflow_state
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_replay import (
	OPEN_INSTANCE_STATUSES,
	MigrationSkip,
	fast_forward,
	replay,
	state_field,
)
from processa.processa_engine.runtime.active_tasks import save_without_version_check, sync_active_tasks
from processa.processa_engine.runtime.common import log_task, task_bpmn_id

if TYPE_CHECKING:
	from processa.processa_engine.doctype.bpmn_process_instance.bpmn_process_instance import (
		BPMNProcessInstance,
	)

# Roles that migrate any process, not only the processes they own.
MIGRATE_ANY_PROCESS_ROLES = ("System Manager", "Business Analyst")


# Assignee modes that hand a step to the next person in a list each time they are asked.
ROTATING_MODES = ("Round Robin", "Load Balancing")


def migrate_record(ctx: frappe._dict, old: "BPMNProcessInstance", idx: int) -> bool:
	"""Move one record, given its old instance or unstarted_record, fully or not at all; True when it moved.
	One that cannot move gets Error Log row idx. Commits nothing: the batch job commits after each record,
	so a refused record's row is kept with it."""
	frappe.db.savepoint("plm_record")
	try:
		if old.name:
			result = replay(ctx, old)
			new = _insert_new_instance(ctx, old, result)
			_copy_history(ctx, old, new)
			_repoint_todos(old, new)
			_retire(old, new)
		else:
			result = fast_forward(ctx, old)
			replaced = _open_on_other_maps(ctx, old)
			for instance in replaced:
				_close_assignments(instance)
			new = _insert_new_instance(ctx, old, result)
			_log_fast_forward(ctx, new, result.steps)
			for instance in replaced:
				_retire(instance, new)
		previous_flag = frappe.flags.bpmn_engine_action
		frappe.flags.bpmn_engine_action = True
		try:
			apply_bpmn_workflow_state(
				old.context_doctype,
				old.context_docname,
				result.new_state,
				triggered_by=frappe.session.user,
			)
		finally:
			frappe.flags.bpmn_engine_action = previous_flag
		_check_settled(new, result.new_state)
	except MigrationSkip as skip:
		frappe.db.rollback(save_point="plm_record")
		log_error_row(ctx.plm.name, old, skip.reason, skip.detail, idx)
		return False
	except JobTimeoutException:
		# run_batch logs the timed-out record together with the ones its batch did not reach.
		raise
	except Exception:
		frappe.db.rollback(save_point="plm_record")
		log_error_row(ctx.plm.name, old, "Error", frappe.get_traceback(with_context=False), idx)
		return False
	return True


def unstarted_record(doctype: str, docname: str) -> frappe._dict:
	"""What migrate_record and log_error_row read from an old instance, for a record that has none."""
	return frappe._dict(
		name=None,
		context_doctype=doctype,
		context_docname=docname,
		active_tasks=[],
		initiated_by=frappe.session.user,
		started_at=now_datetime(),
	)


def _open_on_other_maps(ctx: frappe._dict, record: frappe._dict) -> list["BPMNProcessInstance"]:
	"""The record's open instances on the other maps of the new map's process."""
	maps = other_maps_of_process(ctx.plm.to_model)
	if not maps:
		return []
	names = frappe.get_all(
		"BPMN Process Instance",
		filters={
			"process_model": ["in", maps],
			"context_doctype": record.context_doctype,
			"context_docname": record.context_docname,
			"status": ["in", OPEN_INSTANCE_STATUSES],
		},
		pluck="name",
	)
	return [frappe.get_doc("BPMN Process Instance", name) for name in names]


def _close_assignments(old: "BPMNProcessInstance") -> None:
	"""Close the ToDos of the old instance's Waiting tasks, so the new instance assigns by its own rules."""
	for row in old.active_tasks:
		if row.status == "Waiting":
			for user in split_users(row.assigned_user):
				remove_frappe_assignment(old, user)


def other_maps_of_process(to_model: str) -> list[str]:
	"""The other process maps of the new map's process; empty when the new map names no process."""
	process = frappe.db.get_value("BPMN Process Model", to_model, "process_name")
	if not process:
		return []
	return frappe.get_all(
		"BPMN Process Model", filters={"process_name": process, "name": ["!=", to_model]}, pluck="name"
	)


def log_error_row(
	plm_name: str, old: "BPMNProcessInstance | frappe._dict", reason: str, detail: str, idx: int
) -> None:
	"""Add Legacy Migration Error Log row idx for a record that did not move."""
	frappe.get_doc(
		{
			"doctype": "Legacy Migration Error Log",
			"parent": plm_name,
			"parenttype": "Processa Legacy Migration",
			"parentfield": "error_logs",
			"idx": idx,
			"document_doctype": old.context_doctype,
			"document_name": old.context_docname,
			"old_instance": old.name,
			"reason": reason,
			"error_message": detail,
			"timestamp": now_datetime(),
		}
	).db_insert()


def _insert_new_instance(
	ctx: frappe._dict, old: "BPMNProcessInstance", result: frappe._dict
) -> "BPMNProcessInstance":
	"""The new instance, waiting where the replay stopped; a step keeps its person only while the new map names them.

	Other steps open as in a normal request, with ToDo and email; people the record no longer waits on lose theirs."""
	wf = result.wf
	old_rows = {}
	for row in old.active_tasks:
		if row.status == "Waiting":
			old_rows[task_bpmn_id(result.old_wf.get_task_from_id(UUID(row.task_id)))] = row

	new = frappe.new_doc("BPMN Process Instance")
	new.update(
		{
			"process_model": ctx.plm.to_model,
			"migrated_from": old.name,
			"status": "Completed" if wf.is_completed() else "Active",
			"completed_at": now_datetime() if wf.is_completed() else None,
			"context_doctype": old.context_doctype,
			"context_docname": old.context_docname,
			"initiated_by": old.initiated_by,
			"started_at": old.started_at,
			"serialized_spec": json.dumps(ctx.to_spec),
		}
	)
	extensions = ctx.to_spec.get("user_task_extensions", {})
	new._user_task_extensions = extensions
	for task in bpmn_engine.get_ready_user_tasks(wf):
		bpmn_id = task_bpmn_id(task)
		old_row = old_rows.get(bpmn_id)
		if not old_row or not _same_assignee(new, task, old_row, extensions.get(bpmn_id, {})):
			continue
		row = {
			"task_id": str(task.id),
			"task_name": bpmn_engine.get_task_display_name(task),
			"task_type": bpmn_engine.get_task_type_label(task),
			"status": "Waiting",
			"started_at": now_datetime(),
			"task_actions": extensions.get(bpmn_id, {}).get("taskActions", ""),
			"target_doctype": old.context_doctype,
			"target_docname": old.context_docname,
		}
		for field in ("assigned_user", "assigned_role", "reliever_user", "relieved_user"):
			row[field] = old_row.get(field)
		new.append("active_tasks", row)

	bpmn_engine.clean_doc_from_wf_data(wf)
	new.workflow_state = json.dumps(bpmn_engine.serialize_workflow(wf))
	frappe.only_for([*MIGRATE_ANY_PROCESS_ROLES, "Process Owner"])
	new.insert(ignore_permissions=True)  # perms: the migration acts for the process
	waiting_on = {
		u for row in old.active_tasks if row.status == "Waiting" for u in split_users(row.assigned_user or "")
	}
	sync_active_tasks(new, wf, prev_assigned=waiting_on)
	save_without_version_check(new)
	return new


def _same_assignee(new: "BPMNProcessInstance", task, old_row, cfg: dict) -> bool:
	"""Whether the new map gives the step to the person the old instance had it with.

	A rotating step keeps its person, since asking again would move the rotation on."""
	if cfg.get("assigneeMode") in ROTATING_MODES:
		return True
	return resolve_assignment(new, task) == (old_row.assigned_user or "")


def _check_settled(new: "BPMNProcessInstance", state: str) -> None:
	"""Refuse a move that left the record's status off the mapped state, or a step with nobody able to act."""
	field = state_field(new.context_doctype)
	actual = frappe.db.get_value(new.context_doctype, new.context_docname, field)
	if actual != state:
		raise MigrationSkip(
			"Needs attention: status and step differ",
			_("The process waits after {0}, but the record shows {1}.").format(state, actual or _("nothing")),
		)
	for row in new.active_tasks:
		if row.status != "Waiting":
			continue
		users = split_users(row.assigned_user or "")
		active = [u for u in users if frappe.db.get_value("User", u, "enabled")]
		if not active and not row.assigned_role:
			raise MigrationSkip(
				"Needs attention: no assignee",
				_("Nobody can be assigned {0}: {1}.").format(
					row.task_name,
					_("{0} is disabled or missing").format(", ".join(users))
					if users
					else _("the step names no one"),
				),
			)


def _copy_history(ctx: frappe._dict, old: "BPMNProcessInstance", new: "BPMNProcessInstance") -> None:
	"""Copy the old instance's Activity Log to the new one with original users and times; log the move."""
	fields = [
		"name",
		"creation",
		"modified",
		"owner",
		"modified_by",
		"instance",
		"task_id",
		"task_name",
		"action",
		"timestamp",
		"user",
		"data",
	]
	rows = frappe.get_all(
		"BPMN Activity Log",
		filters={"instance": old.name},
		fields=[f for f in fields if f != "name"],
		order_by="timestamp asc, creation asc",
	)
	values = [
		[frappe.generate_hash(length=10), *(new.name if f == "instance" else row[f] for f in fields[1:])]
		for row in rows
	]
	frappe.db.bulk_insert("BPMN Activity Log", fields=fields, values=values)
	# Its own task id: a "Migrated" row copied from an earlier move must not stop log_task writing this one.
	log_task(
		new,
		f"migrated::{old.name}",
		_("Migrated"),
		"Migrated",
		{"migrated_from": old.name, "migration": ctx.plm.name},
	)


def _log_fast_forward(ctx: frappe._dict, new: "BPMNProcessInstance", steps: list[frappe._dict]) -> None:
	"""Log each user task the fast-forward completed, so a later migration can replay it, then the move."""
	for step in steps:
		log_task(new, step.task_id, step.name, "Completed", {**step.data, "migration": ctx.plm.name})
	log_task(new, f"migrated::{ctx.plm.name}", _("Migrated"), "Migrated", {"migration": ctx.plm.name})


def _repoint_todos(old: "BPMNProcessInstance", new: "BPMNProcessInstance") -> None:
	"""Open process ToDos on the record that name the old instance now name the new one."""
	old_name = re.compile(rf"(?<![\w-]){re.escape(old.name)}(?![\w-])")
	for todo in frappe.get_all(
		"ToDo",
		filters={
			"reference_type": old.context_doctype,
			"reference_name": old.context_docname,
			"type": "Process",
			"status": "Open",
			"description": ["like", f"%{old.name}%"],
		},
		fields=["name", "description"],
	):
		if old_name.search(todo.description):
			frappe.db.set_value("ToDo", todo.name, "description", old_name.sub(new.name, todo.description))


def _retire(old: "BPMNProcessInstance", new: "BPMNProcessInstance") -> None:
	"""Cancel the old instance and its Waiting tasks, and log which instance replaced it."""
	frappe.db.set_value(
		"BPMN Process Instance",
		old.name,
		{"status": "Cancelled", "completed_at": now_datetime()},
		update_modified=False,
	)
	for row in old.active_tasks:
		if row.status == "Waiting":
			frappe.db.set_value("BPMN Active Task", row.name, "status", "Cancelled", update_modified=False)
	log_task(old, "", _("Retired"), "Retired", {"replaced_by": new.name})
