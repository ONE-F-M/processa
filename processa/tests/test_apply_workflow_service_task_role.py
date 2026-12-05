# Copyright (c) 2026, one-fm and contributors
"""An apply_workflow service task is the process acting, so its onlyAllowEdit role is not checked against the user who finished the task before it."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.runtime import dispatch


class TestApplyWorkflowServiceTaskRole(FrappeTestCase):
	def setUp(self):
		self.user = f"reporter-{frappe.generate_hash(length=6)}@service-task-role.test"
		frappe.get_doc(
			{"doctype": "User", "email": self.user, "first_name": "Reporter", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		self.event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "Service task role check",
				"starts_on": frappe.utils.now(),
				"event_type": "Private",
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.user)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_administrator_only_step_runs_for_a_user_without_the_role(self):
		self.assertNotIn("Administrator", frappe.get_roles(self.user))
		instance = frappe._dict(context_doctype="Event", context_docname=self.event.name)
		task_cfg = {"workflowState": "Closed", "docStatus": "0", "onlyAllowEdit": "Administrator"}
		with patch.object(dispatch, "refresh_task_data_from_context"):
			dispatch._apply_workflow(instance, MagicMock(), task_cfg, "Activity_SetPRCreated")
		self.assertEqual(frappe.db.get_value("Event", self.event.name, "status"), "Closed")
