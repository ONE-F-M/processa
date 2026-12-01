# Copyright (c) 2026, one-fm and contributors
"""Docu renames a custom DocType through its two API scripts, and refuses what it must not rename.

The scripts are called the way a browser reaches them, through Frappe's own dispatcher, as the patch installs them.
"""

from unittest import mock

import frappe
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_rename_doctype_scripts as patch

OLD, NEW, OTHER, PROCESS = (
	"Docu Rename Probe Old",
	"Docu Rename Probe New",
	"Docu Rename Probe Other",
	"Docu Rename Probe Process",
)


# Inserting an Error Log starts a process map on some sites; these tests only need the row.
NO_ENGINE_START = "processa.processa_engine.triggers.on_doc_event"


def call(cmd: str, **args):
	frappe.local.form_dict = frappe._dict(cmd=cmd, **args)
	frappe.local.response = frappe._dict(docs=[])
	return execute_cmd(cmd)


def make_doctype(name: str, fields: list) -> None:
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "field:title",
			"fields": fields,
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
		}
	).insert()


class TestDocuRename(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.cleanup()
		patch.execute()
		make_doctype(
			OLD, [{"fieldname": "title", "fieldtype": "Data", "label": "Title", "unique": 1, "reqd": 1}]
		)
		make_doctype(
			OTHER,
			[
				{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
				{"fieldname": "probe", "fieldtype": "Link", "label": "Probe", "options": OLD},
			],
		)
		frappe.get_doc({"doctype": OLD, "title": "rec-1"}).insert()
		frappe.get_doc({"doctype": OTHER, "title": "other-1", "probe": "rec-1"}).insert()
		frappe.get_doc(
			{
				"doctype": "Client Script",
				"name": OLD + "-List",
				"dt": OLD,
				"view": "List",
				"script": "// probe",
				"enabled": 1,
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": PROCESS,
				"description": "probe",
				"process_owner": "Administrator",
				"process_doctypes": [{"document_type": OLD}],
			}
		).insert()
		frappe.db.commit()
		self.addCleanup(self.cleanup)

	def cleanup(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Process", {"name": PROCESS})
		frappe.db.delete("Process Doctype", {"parent": PROCESS})
		frappe.db.delete("Client Script", {"name": ["like", "Docu Rename Probe%"]})
		frappe.db.delete("Error Log", {"method": "docu_rename:" + OLD})
		for name in (OLD, NEW, OTHER):
			if frappe.db.exists("DocType", name):
				frappe.delete_doc("DocType", name, force=True, ignore_permissions=True)  # test cleanup
			frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{name}`")
		frappe.db.commit()

	def test_preview_lists_where_the_name_is_used_and_changes_nothing(self):
		preview = call("docu_preview_rename", old=OLD, new=NEW)
		self.assertEqual(preview["problems"], [])
		counts = {row["label"]: row["count"] for row in preview["references"]}
		self.assertEqual(counts["Link and Table fields"], 1)
		self.assertEqual(counts["Process Doctype rows"], 1)
		self.assertEqual(counts["Client Scripts"], 1)
		self.assertEqual(counts["Records"], 1)
		self.assertTrue(frappe.db.exists("DocType", OLD))
		self.assertFalse(frappe.db.exists("DocType", NEW))

	def test_rename_needs_a_confirmation(self):
		with self.assertRaises(frappe.ValidationError):
			call("docu_rename_doctype", old=OLD, new=NEW)
		self.assertTrue(frappe.db.exists("DocType", OLD))

	def test_a_confirmed_rename_is_queued_and_changes_nothing_until_the_job_runs(self):
		with mock.patch("frappe.utils.safe_exec.enqueue") as enqueue:
			result = call("docu_rename_doctype", old=OLD, new=NEW, confirm=1)
		self.assertEqual((result["status"], result["name"]), ("queued", NEW))
		self.assertTrue(result["started"])
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(enqueue.call_args.args, ("frappe.utils.safe_exec.call_whitelisted_function",))
		self.assertEqual(
			(kwargs["function"], kwargs["queue"], kwargs["job_id"], kwargs["deduplicate"]),
			("docu_run_rename", "long", "docu_rename:" + OLD, True),
		)
		self.assertEqual((kwargs["old"], kwargs["new"]), (OLD, NEW))
		self.assertTrue(frappe.db.exists("DocType", OLD))
		self.assertFalse(frappe.db.exists("DocType", NEW))

	def test_the_job_script_refuses_what_the_preview_refuses(self):
		with self.assertRaises(frappe.ValidationError):
			call("docu_run_rename", old="ToDo", new="Docu Rename Probe Todo")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			call("docu_run_rename", old=OLD, new=NEW)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("DocType", OLD))

	@mock.patch(NO_ENGINE_START, new=lambda *args, **kwargs: None)
	def test_the_status_reports_running_failed_and_done(self):
		started = frappe.utils.now()
		self.assertEqual(call("docu_rename_status", old=OLD, new=NEW, since=started)["status"], "running")
		frappe.log_error(title="docu_rename:" + OLD, message="Deadlock found")
		failed = call("docu_rename_status", old=OLD, new=NEW, since=started)
		self.assertEqual(failed["status"], "failed")
		self.assertIn("Deadlock found", failed["message"])
		frappe.db.delete("Error Log", {"method": "docu_rename:" + OLD})
		call("docu_run_rename", old=OLD, new=NEW)
		done = call("docu_rename_status", old=OLD, new=NEW, since=started)
		self.assertEqual((done["status"], done["name"]), ("done", NEW))
		self.assertTrue(done["modified"])

	@mock.patch(NO_ENGINE_START, new=lambda *args, **kwargs: None)
	def test_a_job_that_fails_leaves_the_form_and_a_note_the_status_reports(self):
		started = frappe.utils.now()
		boom = frappe.QueryDeadlockError("Deadlock found when trying to get lock")
		with mock.patch("frappe.utils.safe_exec.rename_doc", side_effect=boom):
			with self.assertRaises(frappe.QueryDeadlockError):
				call("docu_run_rename", old=OLD, new=NEW)
		self.assertTrue(frappe.db.exists("DocType", OLD))
		failed = call("docu_rename_status", old=OLD, new=NEW, since=started)
		self.assertEqual(failed["status"], "failed")
		self.assertIn("Deadlock found", failed["message"])

	def test_rename_keeps_records_links_list_script_and_process_binding(self):
		result = call("docu_run_rename", old=OLD, new=NEW)
		self.assertIsNone(result)
		self.assertFalse(frappe.db.exists("DocType", OLD))
		self.assertEqual(frappe.get_doc(NEW, "rec-1").title, "rec-1")
		self.assertEqual(frappe.get_meta(OTHER).get_field("probe").options, NEW)
		self.assertEqual(frappe.get_doc(OTHER, "other-1").probe, "rec-1")
		self.assertEqual(frappe.db.get_value("Client Script", NEW + "-List", "dt"), NEW)
		self.assertFalse(frappe.db.exists("Client Script", OLD + "-List"))
		self.assertEqual(
			frappe.get_all("Process Doctype", filters={"parent": PROCESS}, pluck="document_type"), [NEW]
		)

	def test_a_name_that_is_taken_is_refused(self):
		problems = call("docu_preview_rename", old=OLD, new=OTHER)["problems"]
		self.assertTrue(any("already exists" in problem for problem in problems))
		with self.assertRaises(frappe.ValidationError):
			call("docu_rename_doctype", old=OLD, new=OTHER, confirm=1)
		self.assertTrue(frappe.db.exists("DocType", OLD))

	def test_a_reserved_or_badly_formed_name_is_refused(self):
		self.assertTrue(
			any("core DocType" in p for p in call("docu_preview_rename", old=OLD, new="User")["problems"])
		)
		self.assertTrue(
			any("invalid" in p for p in call("docu_preview_rename", old=OLD, new="1 bad-name")["problems"])
		)
		with self.assertRaises(frappe.ValidationError):
			call("docu_rename_doctype", old=OLD, new="1 bad-name", confirm=1)

	def test_a_standard_doctype_is_refused(self):
		problems = call("docu_preview_rename", old="ToDo", new="Docu Rename Probe Todo")["problems"]
		self.assertTrue(any("standard DocType" in problem for problem in problems))
		with self.assertRaises(frappe.ValidationError):
			call("docu_rename_doctype", old="ToDo", new="Docu Rename Probe Todo", confirm=1)
		self.assertTrue(frappe.db.exists("DocType", "ToDo"))

	def test_someone_who_may_not_change_forms_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			call("docu_preview_rename", old=OLD, new=NEW)
		with self.assertRaises(frappe.PermissionError):
			call("docu_rename_doctype", old=OLD, new=NEW, confirm=1)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("DocType", OLD))

	def test_a_second_patch_run_changes_nothing(self):
		before = frappe.db.get_value("Server Script", "Docu: Rename Doctype", "modified")
		patch.execute()
		self.assertEqual(frappe.db.get_value("Server Script", "Docu: Rename Doctype", "modified"), before)
