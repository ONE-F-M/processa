# Copyright (c) 2026, one-fm and contributors
"""complete_task refuses a signature flagged action unless the signing map completes it."""

import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.instances import task_actions

FLAGGED = [{"action": "Confirm", "requireDigitalSignature": "true"}]


class TestACompletionNeedsTheSignatureTheMapFlags(FrappeTestCase):
	def tearDown(self):
		frappe.flags.bpmn_signed_task = None

	def _complete(
		self, actions: list, signed_task: str | None = None, installed: bool = True, action: str = "Confirm"
	):
		"""Complete the task as complete_task does; returns the engine job mock."""
		row = frappe._dict(
			task_id="t1", status="Waiting", task_name="Confirm", task_actions=json.dumps(actions)
		)
		instance = MagicMock(context_doctype="ToDo", context_docname="TD-1", active_tasks=[row])
		apps = ["frappe", "processa", "bumblebee"] if installed else ["frappe", "processa"]
		frappe.flags.bpmn_signed_task = signed_task
		with (
			patch.object(task_actions.frappe, "get_doc", return_value=instance),
			patch.object(task_actions.frappe.db, "get_value", return_value=0),
			patch.object(task_actions.frappe.db, "set_value"),
			patch.object(task_actions, "task_authorization", return_value=(None, None)),
			patch.object(task_actions.frappe, "has_permission", return_value=True),
			patch.object(task_actions.frappe, "get_installed_apps", return_value=apps),
			patch.object(task_actions, "_complete_task_job") as job,
		):
			task_actions.complete_task("INST-1", "t1", data=json.dumps({"action": action}))
		return job

	def test_a_flagged_action_is_refused_outside_the_signing_map(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			self._complete(FLAGGED)

		self.assertIn("needs your digital signature", str(caught.exception))
		self.assertIn("reload the page if the signing window does not open", str(caught.exception))

	def test_the_signing_map_completing_another_task_does_not_open_this_one(self):
		with self.assertRaises(frappe.ValidationError):
			self._complete(FLAGGED, signed_task="t2")

	def test_a_flagged_action_completes_when_the_signing_map_names_the_task(self):
		self._complete(FLAGGED, signed_task="t1").assert_called_once()

	def test_an_unflagged_action_completes(self):
		self._complete([{"action": "Confirm"}]).assert_called_once()

	def test_only_the_submitted_action_is_checked(self):
		actions = [{"action": "Approve", "requireDigitalSignature": "true"}, {"action": "Reject"}]

		self._complete(actions, action="Reject").assert_called_once()

	def test_a_flagged_action_completes_on_a_site_without_bumblebee(self):
		self._complete(FLAGGED, installed=False).assert_called_once()
