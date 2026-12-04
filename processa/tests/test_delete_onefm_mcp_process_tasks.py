import unittest
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import delete_onefm_mcp_process_tasks

RETIRED = "onefm_mcp.zz_retired.weekly_report"
KEPT = "one_fm.zz_kept.weekly_report"
HOURLY = "onefm_mcp.utils.analytics.aggregate_all_conversations_hourly"


class TestDeleteOnefmMcpProcessTasks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("DocType", "Process Task"):
			raise unittest.SkipTest("one_fm is not installed")
		process = frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": "ZZ onefm_mcp Task Cleanup Probe",
				"description": "Test process.",
				"process_owner": "Administrator",
			}
		).insert()
		cls.tasks = {}
		for method in (RETIRED, KEPT):
			frappe.get_doc(
				{
					"doctype": "Method",
					"method": method,
					"document_type": "ToDo",
					"description": "Test method.",
				}
			).insert()
			cls.tasks[method] = (
				frappe.get_doc(
					{
						"doctype": "Process Task",
						"process_name": process.name,
						"task": "Test task for " + method,
						"task_type": "Routine",
						"coordination_needed": "No",
						"is_erp_task": 1,
						"is_automated": 1,
						"is_active": 0,
						"method": method,
					}
				)
				.insert()
				.name
			)
		for method in (RETIRED, KEPT, HOURLY):
			if not frappe.db.exists("Scheduled Job Type", {"method": method}):
				frappe.get_doc(
					{"doctype": "Scheduled Job Type", "method": method, "frequency": "Weekly"}
				).insert()

	def test_retired_records_go_in_order_and_others_stay(self):
		delete_onefm_mcp_process_tasks.execute()

		self.assertFalse(frappe.db.exists("Scheduled Job Type", {"method": RETIRED}))
		self.assertFalse(frappe.db.exists("Process Task", self.tasks[RETIRED]))
		self.assertFalse(frappe.db.exists("Method", RETIRED))
		self.assertFalse(frappe.db.exists("Method", {"name": ["like", "onefm_mcp.%"]}))
		self.assertFalse(frappe.db.exists("Process Task", {"method": ["like", "onefm_mcp.%"]}))

		self.assertTrue(frappe.db.exists("Process Task", self.tasks[KEPT]))
		self.assertTrue(frappe.db.exists("Method", KEPT))
		self.assertTrue(frappe.db.exists("Scheduled Job Type", {"method": KEPT}))
		self.assertTrue(frappe.db.exists("Scheduled Job Type", {"method": HOURLY}))

	def test_a_second_run_changes_nothing(self):
		delete_onefm_mcp_process_tasks.execute()
		before = (
			frappe.db.count("Process Task"),
			frappe.db.count("Method"),
			frappe.db.count("Scheduled Job Type"),
		)

		delete_onefm_mcp_process_tasks.execute()

		self.assertEqual(
			before,
			(
				frappe.db.count("Process Task"),
				frappe.db.count("Method"),
				frappe.db.count("Scheduled Job Type"),
			),
		)

	def test_a_site_without_one_fm_is_left_alone(self):
		method = frappe.get_doc(
			{
				"doctype": "Method",
				"method": "onefm_mcp.zz_guard.job",
				"document_type": "ToDo",
				"description": "Test.",
			}
		).insert()
		real_exists = frappe.db.exists

		def exists(doctype, name=None, *args, **kwargs):
			if doctype == "DocType" and name in ("Process Task", "Method"):
				return None
			return real_exists(doctype, name, *args, **kwargs)

		with patch.object(frappe.db, "exists", side_effect=exists):
			delete_onefm_mcp_process_tasks.execute()

		self.assertTrue(frappe.db.exists("Method", method.name))
