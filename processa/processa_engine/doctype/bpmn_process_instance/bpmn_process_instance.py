# Copyright (c) 2026, one-fm and contributors

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder import Criterion, DocType
from frappe.query_builder.functions import Coalesce, Concat, Locate, Replace
from pypika.terms import Tuple

from processa.processa_engine import runtime
from processa.processa_engine.audit import is_bpmn_super_user

ADMIN_ROLES = frozenset({"System Manager", "Process Owner"})
READ_PTYPES = frozenset({"read", "select", "print", "email", "export", "report"})


def has_permission(doc, ptype: str = "read", user: str | None = None, debug: bool = False) -> bool:
	"""Admins may do anything; others may only read a run they took part in."""
	user = user or frappe.session.user
	if user == "Administrator" or ADMIN_ROLES & set(frappe.get_roles(user)):
		return True
	if ptype not in READ_PTYPES:
		return False
	return is_bpmn_super_user(user) or _took_part(doc.name, user) or _may_act_on_open_step(doc, user)


def get_permission_query_conditions(user: str | None = None) -> str:
	"""Limit lists and reports to the runs the user took part in."""
	user = user or frappe.session.user
	if ADMIN_ROLES & set(frappe.get_roles(user)) or is_bpmn_super_user(user):
		return ""
	criterion = _took_part_criterion(DocType("BPMN Process Instance"), user)
	return criterion.get_sql(quote_char="`", with_namespace=True)


def get_active_task_query_conditions(user: str | None = None) -> str:
	"""Limit lists of task rows to the runs the user took part in."""
	user = user or frappe.session.user
	if not get_permission_query_conditions(user):
		return ""
	instance = DocType("BPMN Process Instance")
	visible = frappe.qb.from_(instance).select(instance.name).where(_took_part_criterion(instance, user))
	return DocType("BPMN Active Task").parent.isin(visible).get_sql(quote_char="`", with_namespace=True)


def approved_contingency(ctc, user: str) -> Criterion:
	"""The condition for an approved Contingency Task Completion that lets ``user`` act."""
	# The process sets workflow_state via apply_workflow and status via update_field.
	return (
		(ctc.process_owner_user == user)
		& ((ctc.workflow_state == "Approved") | (ctc.status == "Approved"))
		& (ctc.status != "Expired")
		& (ctc.docstatus == 1)
	)


def _took_part(instance_name: str, user: str) -> bool:
	return bool(_runs_taken_part_in(user, instance_name).run())


def _took_part_criterion(instance, user: str) -> Criterion:
	# A derived table lets MariaDB build the list once instead of testing every run.
	runs = _runs_taken_part_in(user).as_("taken_part")
	return instance.name.isin(frappe.qb.from_(runs).select(runs.name))


def _runs_taken_part_in(user: str, run: str | None = None):
	"""Runs the user started, was assigned a step of, may take by role, acted on or covers."""
	# Imported lazily: assignment.py pulls in the processa_engine.engine package, which is fragile across SpiffWorkflow versions.
	from processa.processa_engine.assignment import users_relieved_by

	instance = DocType("BPMN Process Instance")
	task = DocType("BPMN Active Task")
	log = DocType("BPMN Activity Log")
	ctc = DocType("Contingency Task Completion")
	covered = [user, *users_relieved_by(user)]
	assigned = (
		_lists_any(task.assigned_user, covered)
		| _lists_any(task.relieved_user, covered)
		| _lists_any(task.reliever_user, [user])
		| _lists_any(task.other_allowed_users, [user])
	)
	by_role = (Coalesce(task.assigned_user, "") == "") & task.assigned_role.isin(frappe.get_roles(user))
	contingency = (
		frappe.qb.from_(ctc)
		.select(ctc.context_doctype, ctc.context_docname)
		.where(approved_contingency(ctc, user))
	)

	started = frappe.qb.from_(instance).select(instance.name.as_("name")).where(instance.initiated_by == user)
	tasks = (
		frappe.qb.from_(task)
		.select(task.parent)
		.where((task.parenttype == "BPMN Process Instance") & (assigned | by_role))
	)
	acted = frappe.qb.from_(log).select(log.instance).where(log.user == user)
	covering = (
		frappe.qb.from_(instance)
		.select(instance.name)
		.where(Tuple(instance.context_doctype, instance.context_docname).isin(contingency))
	)
	if run:
		started = started.where(instance.name == run)
		tasks = tasks.where(task.parent == run)
		acted = acted.where(log.instance == run)
		covering = covering.where(instance.name == run)
	return started.union(tasks).union(acted).union(covering)


def _lists_any(field, users: list) -> Criterion:
	"""Whether a comma-separated user field names one of ``users``."""
	joined = Concat(",", Replace(Coalesce(field, ""), " ", ""), ",")
	return Criterion.any([Locate(f",{user},", joined) > 0 for user in users])


def _may_act_on_open_step(doc, user: str) -> bool:
	"""A waiting step with no assignee or role is open to readers of the linked record."""
	if not (doc.context_doctype and doc.context_docname):
		return False
	if not any(
		row.status == "Waiting" and not row.assigned_user and not row.assigned_role for row in doc.active_tasks
	):
		return False
	return frappe.has_permission(doc.context_doctype, "read", doc.context_docname, user=user)


class BPMNProcessInstance(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from processa.processa_engine.doctype.bpmn_active_task.bpmn_active_task import BPMNActiveTask

		active_tasks: DF.Table[BPMNActiveTask]
		buffered_messages: DF.JSON | None
		completed_at: DF.Datetime | None
		context_docname: DF.DynamicLink | None
		context_doctype: DF.Link | None
		engine_in_progress: DF.Check
		initiated_by: DF.Link | None
		migrated_from: DF.Link | None
		parent_instance: DF.Link | None
		parent_task_id: DF.Data | None
		process_model: DF.Link
		serialized_spec: DF.JSON | None
		start_event_id: DF.Data | None
		started_at: DF.Datetime | None
		status: DF.Literal["Queued", "Active", "Completed", "Errored", "Cancelled", "Suspended"]
		waiting_for_ai: DF.Check
		waiting_for_human: DF.Data | None
		workflow_state: DF.JSON | None
	# end: auto-generated types

	"""A running execution of a BPMN Process Model. The runtime package does the work; these methods call it."""

	def start(self, initial_data: dict | None = None):
		"""Build the workflow from the model's compiled spec and run it to the first wait."""
		runtime.start.start(self, initial_data)

	def advance(self, task_id: str, data: dict | None = None) -> list:
		"""Complete a READY User Task with the user's data and run on; returns the waiting tasks."""
		return runtime.advance.advance(self, task_id, data)

	def receive_message(self, message_name: str, payload: dict | None = None, buffer: bool = False) -> list:
		"""Deliver a BPMN message, or keep it for later when buffer is True; returns the waiting tasks."""
		return runtime.messages.receive_message(self, message_name, payload, buffer)

	def resume_parked_ai(self, kind: str, task_id: str):
		"""Run one parked AI unit inside its bpmn_ai_agent job and carry the flow on."""
		runtime.parked_ai.resume_parked_ai(self, kind, task_id)

	def retry_failed_step(self):
		"""Run an Errored instance again from its last saved state."""
		runtime.advance.retry_failed_step(self)

	def get_parked_ai_units(self) -> list:
		"""The AI units currently parked on this instance."""
		return runtime.parked_ai.get_parked_ai_units(self)

	def get_active_tasks_summary(self) -> list:
		"""The waiting User Tasks as dicts, for API responses and the Processa frontend."""
		return runtime.active_tasks.get_active_tasks_summary(self)

	def complete_ai_human_task(self, task_id: str, data: dict | None = None) -> None:
		"""Complete a suspended agent's human task and resume the agent."""
		runtime.human_tasks.complete_ai_human_task(self, task_id, data)

	def complete_a2a_human_task(self, task_id: str, data: dict | None = None) -> None:
		"""Send a person's answer back to the remote agent that asked."""
		runtime.remote_waits.complete_a2a_human_task(self, task_id, data)

	def log_operator_action(self, action: str, reason: str) -> None:
		"""Record an operator's cancel, suspend, resume or retry with who did it and why."""
		# log_task drops a repeat of the same task_id and action, so every operator action gets its own id.
		runtime.common.log_task(
			self,
			task_id=f"instance-{action.lower()}::{frappe.generate_hash(length=10)}",
			task_name=_("Instance {0}").format(action.lower()),
			action=action,
			data={"reason": reason},
		)

	def _dispatch_service_task(self, task, task_cfg_override: dict | None = None):
		"""shape_tools.execute_shape dispatches through the instance, so its tests can hand in a stand-in."""
		return runtime.dispatch.dispatch_service_task(self, task, task_cfg_override)
