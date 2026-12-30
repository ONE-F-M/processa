# Copyright (c) 2026, one-fm and contributors
"""Move one record to the new map: a new instance from the replay, history and ToDos moved, old retired.
Also gives the waiting steps of migrated records the assignee and ToDo their map names."""

import json
import re
import time
from typing import TYPE_CHECKING
from uuid import UUID

import frappe
from frappe import _
from frappe.utils import now_datetime, sbool
from frappe.utils.background_jobs import is_job_enqueued
from frappe.utils.csvutils import to_csv
from rq.timeouts import JobTimeoutException

from processa.processa_engine import engine as bpmn_engine
from processa.processa_engine.assignment import (
	add_frappe_assignment,
	remove_frappe_assignment,
	resolve_assignment,
	split_users,
	users_in_roles,
)
from processa.processa_engine.audit import apply_bpmn_workflow_state
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_replay import (
	OPEN_INSTANCE_STATUSES,
	MigrationSkip,
	TaskNotFoundException,
	TaskState,
	fast_forward,
	replay,
	state_field,
)
from processa.processa_engine.runtime.active_tasks import save_without_version_check, sync_active_tasks
from processa.processa_engine.runtime.common import A2A_HUMAN_PREFIX, AI_HUMAN_PREFIX, instance_spec, log_task, store_spec, task_bpmn_id

if TYPE_CHECKING:
	from processa.processa_engine.doctype.bpmn_process_instance.bpmn_process_instance import (
		BPMNProcessInstance,
	)

# Roles that migrate any process, not only the processes they own.
MIGRATE_ANY_PROCESS_ROLES = ("System Manager", "Business Analyst")


# Assignee modes that hand a step to the next person in a list each time they are asked.
ROTATING_MODES = ("Round Robin", "Load Balancing")

REPAIR_JOB_ID = "processa-legacy-migration-assignment-repair"

# Tries per record before a database deadlock is logged as an error.
DEADLOCK_ATTEMPTS = 3


def migrate_record(ctx: frappe._dict, old: "BPMNProcessInstance", idx: int, attempt: int = 1) -> bool:
	"""Move one record, given its old instance or unstarted_record, fully or not at all; True when it moved.
	One that cannot move gets Error Log row idx; a deadlock is retried up to DEADLOCK_ATTEMPTS times first.
	Commits nothing: the batch job commits after each record, so a refused record's row is kept with it."""
	frappe.db.savepoint("plm_record")
	frappe.flags.processa_migrating_record = (old.context_doctype, old.context_docname)
	try:
		if old.name:
			_check_assignees_enabled(old)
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
				migrating=True,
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
	except frappe.QueryDeadlockError:
		# MariaDB has rolled back the whole transaction, savepoint plm_record with it.
		frappe.db.rollback()
		if attempt < DEADLOCK_ATTEMPTS:
			time.sleep(0.5 * attempt)
			return migrate_record(ctx, old, idx, attempt + 1)
		log_error_row(ctx.plm.name, old, "Error", frappe.get_traceback(with_context=False), idx)
		return False
	except Exception:
		frappe.db.rollback(save_point="plm_record")
		log_error_row(ctx.plm.name, old, "Error", frappe.get_traceback(with_context=False), idx)
		return False
	finally:
		frappe.flags.processa_migrating_record = None
	return True


def skip_mandatory_while_migrating(doc, method=None):
	"""Saves of the record migrate_record is moving skip the required-field check, map script saves included."""
	if frappe.flags.processa_migrating_record == (doc.doctype, doc.name):
		doc.flags.ignore_mandatory = True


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
			"compiled_spec": store_spec(json.dumps(ctx.to_spec)),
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


def _check_assignees_enabled(old: "BPMNProcessInstance") -> None:
	"""Refuse a record whose old waiting step is assigned to, or relieved by, a disabled or missing user."""
	for row in old.active_tasks:
		if row.status != "Waiting":
			continue
		users = [*split_users(row.assigned_user or ""), *split_users(row.reliever_user or "")]
		reason = _disabled(users)
		if reason:
			raise MigrationSkip(
				"Assigned User Disabled",
				_("{0} waits at {1}. {2}").format(old.name, row.task_name, reason),
			)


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


@frappe.whitelist(methods=["POST"])
def repair_migrated_assignments(apply: bool = False) -> str:
	"""Queue the repair of migrated records' waiting steps; changes no record unless apply. System Manager only."""
	frappe.only_for("System Manager")
	if is_job_enqueued(REPAIR_JOB_ID):
		frappe.throw(_("A repair is already running. Wait for its report before starting another."))
	frappe.enqueue(
		"processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_move.run_assignment_repair",
		queue="long",
		timeout=3600,
		job_id=REPAIR_JOB_ID,
		deduplicate=True,
		apply=sbool(apply),
		user=frappe.session.user,
	)
	return _(
		"The repair is queued. The report is saved as a private File and you will be told when it is ready."
	)


def run_assignment_repair(apply: bool, user: str) -> dict:
	"""Give each waiting step of a migrated record the assignee and ToDo a normal request gives it, with no email.
	Each instance is its own transaction: committed when apply, rolled back otherwise. Saves a CSV report."""
	report = []
	for name, migration in _migrated_open_instances().items():
		try:
			report += _repair_instance(name, migration, apply)
		except JobTimeoutException:
			raise
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=_("Legacy migration repair failed for {0}").format(name))
			# Keeps the Error Log row even in a dry run, whose other writes were just rolled back.
			frappe.db.commit()  # nosemgrep
			report.append([name, migration, "", "", "", "", "", _("Error: see the Error Log")])
			continue
		if apply:
			# One transaction per instance, so no live record stays locked for the whole run.
			frappe.db.commit()  # nosemgrep
		else:
			frappe.db.rollback()
	outcomes = {}
	for row in report:
		key = row[-1].split(":")[0]
		outcomes[key] = outcomes.get(key, 0) + 1
	header = [
		_("Instance"),
		_("Migration"),
		_("DocType"),
		_("Record"),
		_("Step"),
		_("Assignee Before"),
		_("Assignee After"),
		_("Outcome"),
	]
	file_url = (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"legacy-migration-repair-{'applied' if apply else 'dry-run'}-{now_datetime():%Y%m%d-%H%M%S}.csv",
				"content": to_csv([header, *report]),
				"is_private": 1,
			}
		)
		.insert()
		.file_url
	)
	frappe.publish_realtime(
		"msgprint",
		_("Legacy migration repair ({0}) checked {1} steps. Report: {2}").format(
			_("applied") if apply else _("dry run"), len(report), file_url
		),
		user=user,
		after_commit=True,
	)
	return {"applied": apply, "steps": len(report), "outcomes": outcomes, "report": file_url}


def _migrated_open_instances() -> dict:
	"""Active instances a migration created or moved, by name, with the migration that did it."""
	logs = frappe.get_all(
		"BPMN Activity Log",
		or_filters=[["action", "=", "Migrated"], ["data", "like", '%"migrated": true%']],
		fields=["instance", "data"],
		order_by="timestamp asc",
	)
	migrations = {}
	for log in logs:
		migrations.setdefault(log.instance, _migration_of(log.data))
	active = frappe.get_all(
		"BPMN Process Instance",
		filters={"name": ["in", list(migrations)], "status": "Active"},
		pluck="name",
		order_by="name asc",
	)
	return {name: migrations[name] for name in active}


def _migration_of(data: str | None) -> str:
	"""The migration named in an Activity Log payload; empty when the payload is not a JSON object."""
	try:
		parsed = json.loads(data or "{}")
	except ValueError:
		return ""
	if not isinstance(parsed, dict):
		return ""
	return parsed.get("migration") or ""


def _repair_instance(name: str, migration: str, apply: bool) -> list[list]:
	"""One report row per waiting step of the instance; with apply, writes only the steps it fills, and their ToDos."""
	instance = frappe.get_doc("BPMN Process Instance", name)
	spec = instance_spec(instance)
	instance._user_task_extensions = spec.get("user_task_extensions", {})
	wf = bpmn_engine.restore_workflow(
		json.loads(instance.workflow_state), instance.context_doctype, instance.context_docname
	)
	differs = _state_differs(instance, wf, spec)
	report = []
	for row in instance.active_tasks:
		if row.status != "Waiting":
			continue
		if str(row.task_id).startswith((AI_HUMAN_PREFIX, A2A_HUMAN_PREFIX)):
			continue
		before = row.assigned_user or ""
		filled = not before and not row.assigned_role
		outcome = differs or _fill_assignee(instance, wf, row)
		missing = []
		if not outcome:
			missing = [u for u in split_users(row.assigned_user) if not _has_open_todo(instance, u)]
			outcome = _repair_outcome(row, before, missing)
			if apply:
				outcome = _apply_step(instance, row, filled, missing) or outcome
		report.append(
			[
				name,
				migration,
				instance.context_doctype,
				instance.context_docname,
				row.task_name,
				before,
				row.assigned_user or row.assigned_role or "",
				outcome,
			]
		)
	return report


def _apply_step(instance: "BPMNProcessInstance", row, filled: bool, missing: list[str]) -> str:
	"""Write a repaired step and its ToDos, under a lock on the step row; the outcome instead when the step moved on.
	Raises when a write did not hold, so the caller rolls the whole instance back."""
	current = frappe.db.get_value(
		"BPMN Active Task",
		row.name,
		["status", "assigned_user", "assigned_role"],
		as_dict=True,
		for_update=True,
	)
	if (
		not current
		or current.status != "Waiting"
		or (filled and (current.assigned_user or current.assigned_role))
	):
		return _("Skipped: the step changed while the repair ran")
	if filled:
		frappe.db.set_value(
			"BPMN Active Task",
			row.name,
			{
				"assigned_user": row.assigned_user,
				"assigned_role": row.assigned_role,
				"relieved_user": row.relieved_user,
				"reliever_user": row.reliever_user,
				"task_actions": row.task_actions,
				"other_allowed_users": row.other_allowed_users,
			},
			update_modified=False,
		)
	for user in missing:
		add_frappe_assignment(instance, user, row.task_name)
	saved = frappe.db.get_value("BPMN Active Task", row.name, "assigned_user") or ""
	lost = saved != (row.assigned_user or "")
	if not lost:
		lost = any(not _has_open_todo(instance, u) for u in missing)
	if lost:
		raise frappe.ValidationError(_("The assignee or ToDo of {0} did not save.").format(row.task_name))
	return ""


def _state_differs(instance: "BPMNProcessInstance", wf, spec: dict) -> str:
	"""Why the record's status is not the one the process last set; empty when they agree or nothing was set."""
	set_states = {
		bpmn_id: cfg["workflowState"]
		for bpmn_id, cfg in spec.get("service_task_extensions", {}).items()
		if cfg.get("workflowState")
	}
	done = [t for t in wf.get_tasks(state=TaskState.COMPLETED) if task_bpmn_id(t) in set_states]
	field = state_field(instance.context_doctype)
	if not done or not field:
		return ""
	expected = set_states[task_bpmn_id(max(done, key=lambda t: t.last_state_change))]
	actual = frappe.db.get_value(instance.context_doctype, instance.context_docname, field)
	if actual == expected:
		return ""
	return _("Needs attention: the process last set {0}, the record shows {1}").format(
		expected, actual or _("nothing")
	)


def _fill_assignee(instance: "BPMNProcessInstance", wf, row) -> str:
	"""Give a step with no assignee the one its map names, as a normal request would; the reason when it cannot."""
	if row.assigned_user or row.assigned_role:
		return _disabled(split_users(row.assigned_user))
	try:
		task = wf.get_task_from_id(UUID(row.task_id))
	except (TaskNotFoundException, ValueError):
		return _("Needs attention: the step is not in the process")
	if task.state != TaskState.READY:
		return _("Needs attention: the process is not waiting at this step")
	user = resolve_assignment(instance, task) or task.data.get("assigned_user") or ""
	role = task.data.get("assigned_role") or ""
	if not user and not role:
		return _("Needs attention: no assignee")
	reason = _disabled(split_users(user))
	if reason:
		return reason
	cfg = instance._user_task_extensions.get(task_bpmn_id(task), {})
	pairs = instance._relief_pairs
	row.assigned_user = user
	row.assigned_role = role
	row.relieved_user = ",".join(p[0] for p in pairs)
	row.reliever_user = ",".join(p[1] for p in pairs)
	row.task_actions = row.task_actions or cfg.get("taskActions", "")
	row.other_allowed_users = row.other_allowed_users or users_in_roles(cfg.get("extendToRole", ""))
	return ""


def _disabled(users: list[str]) -> str:
	"""The reason a step cannot go to these users, when one of them is disabled or missing."""
	disabled = [u for u in users if not frappe.db.get_value("User", u, "enabled")]
	return _("Needs attention: {0} is disabled or missing").format(", ".join(disabled)) if disabled else ""


def _has_open_todo(instance: "BPMNProcessInstance", user: str) -> bool:
	return bool(
		frappe.db.exists(
			"ToDo",
			{
				"reference_type": instance.context_doctype,
				"reference_name": instance.context_docname,
				"allocated_to": user,
				"status": "Open",
			},
		)
	)


def _repair_outcome(row, before: str, missing: list[str]) -> str:
	if not row.assigned_user:
		return _("Assigned to role")
	if not before:
		return _("Assigned")
	if missing:
		return _("ToDo added")
	return _("Already assigned")
