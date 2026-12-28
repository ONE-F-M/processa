from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import lookups
from processa.patches.v1_0 import only_admins_change_process_instances
from processa.processa_engine.instances import starting, task_actions

RUN = "BPMN Process Instance"


class TestInstanceReadAccess(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.starter = _user("starter")
		self.assignee = _user("assignee")
		self.outsider = _user("outsider")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_an_unrelated_employee_cannot_open_list_or_read_the_files_of_a_run(self):
		run = self.make_run()
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{run.name}.txt",
				"content": run.name,
				"is_private": 1,
				"attached_to_doctype": RUN,
				"attached_to_name": run.name,
			}
		).insert(ignore_permissions=True)  # test fixture

		self.assertTrue(_may("read", run, self.starter))
		self.assertTrue(_may_download(file.name, self.starter))
		self.assertFalse(_may("read", run, self.outsider))
		self.assertFalse(_may_download(file.name, self.outsider))
		self.assertNotIn(run.name, _listed(self.outsider))

	def test_task_rows_of_an_unrelated_run_are_not_listed(self):
		run = self.make_run({"assigned_user": self.assignee})

		self.assertEqual(_task_rows(run, self.assignee), 1)
		self.assertEqual(_task_rows(run, self.outsider), 0)

	def test_only_admins_edit_or_delete_a_run(self):
		run = self.make_run()
		owner = _user("owner", "Process Owner")

		for ptype in ("create", "write", "delete", "share"):
			self.assertFalse(_may(ptype, run, self.starter), ptype)
			self.assertTrue(_may(ptype, run, owner), ptype)

	def test_everyone_who_took_part_reads_the_run(self):
		for field, value in (
			("assigned_user", f"someone@example.com, {self.assignee}"),
			("other_allowed_users", self.assignee),
			("relieved_user", self.assignee),
			("reliever_user", self.assignee),
		):
			run = self.make_run({field: value, "status": "Completed"})
			self.assertTrue(_may("read", run, self.assignee), field)
			self.assertIn(run.name, _listed(self.assignee), field)

	def test_a_longer_user_name_is_not_a_match(self):
		run = self.make_run({"assigned_user": f"x{self.assignee}"})

		self.assertFalse(_may("read", run, self.assignee))

	def test_a_role_counts_only_while_the_step_has_no_assignee(self):
		holder = _user("holder", "Recruiter")
		open_to_role = self.make_run({"assigned_role": "Recruiter"})
		taken = self.make_run({"assigned_role": "Recruiter", "assigned_user": self.assignee})

		self.assertTrue(_may("read", open_to_role, holder))
		self.assertFalse(_may("read", taken, holder))
		self.assertEqual(_listed(holder) & {open_to_role.name, taken.name}, {open_to_role.name})

	def test_acting_on_a_run_keeps_it_readable(self):
		run = self.make_run()
		_row("BPMN Activity Log", instance=run.name, user=self.assignee)

		self.assertTrue(_may("read", run, self.assignee))
		self.assertIn(run.name, _listed(self.assignee))

	def test_the_reliever_of_an_assignee_reads_the_run(self):
		run = self.make_run({"assigned_user": self.assignee})
		employee = _row("Employee", user_id=self.assignee, status="Vacation")
		_row(
			"Leave Application",
			employee=employee,
			status="Approved",
			from_date=frappe.utils.today(),
			to_date=frappe.utils.today(),
			reliever_user_id=self.outsider,
		)

		self.assertTrue(_may("read", run, self.outsider))
		self.assertIn(run.name, _listed(self.outsider))

	def test_an_approved_contingency_holder_reads_the_run(self):
		record = _note(self.assignee)
		run = self.make_run(context=record)
		_row(
			"Contingency Task Completion",
			context_doctype="Note",
			context_docname=record,
			process_owner_user=self.outsider,
			status="Approved",
			docstatus=1,
		)

		self.assertTrue(_may("read", run, self.outsider))
		self.assertIn(run.name, _listed(self.outsider))

	def test_an_unassigned_step_is_open_to_readers_of_the_record(self):
		run = self.make_run({}, context=_note(self.assignee))

		self.assertTrue(_may("read", run, self.assignee))
		self.assertFalse(_may("read", run, self.outsider))

	def test_an_assignee_reaches_the_completion_checks_and_an_outsider_does_not(self):
		run = self.make_run({"assigned_user": self.assignee}, engine_in_progress=1)

		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			task_actions.complete_task(run.name, "task")

		frappe.set_user(self.assignee)
		with self.assertRaisesRegex(frappe.ValidationError, "is processing"):
			task_actions.complete_task(run.name, "task")

	def test_a_message_needs_the_linked_record_or_a_part_in_the_run(self):
		run = self.make_run(context=_note(self.assignee))

		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			starting.send_message("ping", instance_name=run.name)

		frappe.set_user(self.assignee)
		with patch(
			"processa.processa_engine.doctype.bpmn_process_instance.bpmn_process_instance"
			".BPMNProcessInstance.receive_message",
			return_value=[],
		) as receive:
			starting.send_message("ping", instance_name=run.name)
		receive.assert_called_once()

	def test_the_patch_leaves_other_roles_and_shares_reading_only(self):
		run = self.make_run()
		perm = _row("Custom DocPerm", parent=RUN, role="Recruiter", read=1, write=1, create=1, delete=1)
		share = _row("DocShare", share_doctype=RUN, share_name=run.name, user=self.outsider, read=1, write=1)

		only_admins_change_process_instances.execute()

		rights = frappe.db.get_value("Custom DocPerm", perm, ["read", "write", "create", "delete"])
		self.assertEqual(rights, (1, 0, 0, 0))
		self.assertEqual(frappe.db.get_value("DocShare", share, ["read", "write"]), (1, 0))

	def test_buttons_and_filters_hide_what_the_user_cannot_read(self):
		record = _note(self.assignee)
		self.make_run({"assigned_user": self.assignee}, context=record)
		stranger = _user("stranger")

		frappe.set_user(stranger)
		self.assertEqual(task_actions.get_active_bpmn_tasks("Note", record), [])
		self.assertNotIn("Note", [row["value"] for row in lookups.get_context_doctypes("Note")])

		frappe.set_user(self.assignee)
		self.assertEqual(len(task_actions.get_active_bpmn_tasks("Note", record)), 1)
		self.assertIn("Note", [row["value"] for row in lookups.get_context_doctypes("Note")])

	def test_only_admins_retry_an_ai_task(self):
		run = self.make_run({"assigned_user": self.assignee})

		frappe.set_user(self.assignee)
		with self.assertRaises(frappe.PermissionError):
			task_actions.retry_ai_task(run.name, "task")

	def make_run(self, task: dict | None = None, context: str | None = None, **values):
		rows = [] if task is None else [{"task_id": "task", "status": "Waiting", **task}]
		run = frappe.get_doc(
			{
				"doctype": RUN,
				"process_model": "Read Access Test",
				"status": "Active",
				"initiated_by": self.starter,
				"context_doctype": "Note" if context else None,
				"context_docname": context,
				"active_tasks": rows,
				**values,
			}
		)
		run.flags.ignore_links = True
		return run.insert(ignore_permissions=True, ignore_mandatory=True)  # test fixture


def _may(ptype: str, run, user: str) -> bool:
	return frappe.has_permission(RUN, ptype, doc=run.name, user=user)


def _may_download(file_name: str, user: str) -> bool:
	"""The check a file download applies."""
	current = frappe.session.user
	frappe.set_user(user)
	try:
		return frappe.get_doc("File", file_name).is_downloadable()
	finally:
		frappe.set_user(current)


def _task_rows(run, user: str) -> int:
	current = frappe.session.user
	frappe.set_user(user)
	try:
		filters = {"parent": run.name}
		return len(frappe.get_list("BPMN Active Task", filters=filters, fields=["name"], parent_doctype=RUN))
	finally:
		frappe.set_user(current)


def _listed(user: str) -> set:
	current = frappe.session.user
	frappe.set_user(user)
	try:
		return set(frappe.get_list(RUN, pluck="name", limit_page_length=0))
	finally:
		frappe.set_user(current)


def _user(label: str, *extra_roles) -> str:
	email = f"run-access-{label}@example.com"
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": label, "send_welcome_email": 0}
		).insert(ignore_permissions=True)  # test fixture
	for role in ("Employee", *extra_roles):
		if not frappe.db.exists("Has Role", {"parent": email, "role": role}):
			# Inserted directly: saving the User drops Employee without an Employee record.
			_row("Has Role", parent=email, parenttype="User", parentfield="roles", role=role)
	frappe.db.set_value("User", email, "user_type", "System User")
	frappe.clear_cache(user=email)
	return email


def _note(owner: str) -> str:
	"""A private Note, which only its owner can read."""
	note = frappe.get_doc({"doctype": "Note", "title": frappe.generate_hash(length=10), "public": 0})
	note.insert(ignore_permissions=True)  # test fixture
	note.db_set("owner", owner)
	return note.name


def _row(doctype: str, **values) -> str:
	doc = frappe.get_doc({"doctype": doctype, "name": frappe.generate_hash(length=10), **values})
	doc.db_insert()
	return doc.name
