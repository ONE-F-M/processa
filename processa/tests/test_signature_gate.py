# Copyright (c) 2026, one-fm and contributors
"""complete_task refuses an action the process map flags for a digital signature until Bumblebee reports it signed."""

import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.instances import task_actions

STARTED_AT = "2026-12-15 10:00:00"


class TestACompletionNeedsTheSignatureTheMapFlags(FrappeTestCase):
	def _complete(self, actions: list, status: str, installed: bool = True, action: str = "Confirm"):
		"""Complete the task as complete_task does; returns the signature_status mock and the engine job mock."""
		row = frappe._dict(
			task_id="t1", status="Waiting", task_name="Confirm", task_actions=json.dumps(actions), started_at=STARTED_AT
		)
		instance = MagicMock(context_doctype="ToDo", context_docname="TD-1", active_tasks=[row])
		signature_status = MagicMock(return_value=status)
		apps = ["frappe", "processa", "bumblebee"] if installed else ["frappe", "processa"]
		with (
			patch.object(task_actions.frappe, "get_doc", return_value=instance),
			patch.object(task_actions.frappe.db, "get_value", return_value=0),
			patch.object(task_actions.frappe.db, "set_value"),
			patch.object(task_actions, "task_authorization", return_value=(None, None)),
			patch.object(task_actions.frappe, "has_permission", return_value=True),
			patch.object(task_actions.frappe, "get_installed_apps", return_value=apps),
			patch.object(task_actions.frappe, "get_attr", return_value=signature_status),
			patch.object(task_actions, "_complete_task_job") as job,
		):
			task_actions.complete_task("INST-1", "t1", data=json.dumps({"action": action}))
		return signature_status, job

	def test_a_flagged_action_is_refused_until_the_user_has_signed(self):
		flagged = [{"action": "Confirm", "requireDigitalSignature": "true"}]
		with self.assertRaises(frappe.ValidationError) as caught:
			self._complete(flagged, "required")

		self.assertIn("needs your digital signature", str(caught.exception))
		self.assertIn("reload the page if the signing window does not open", str(caught.exception))

	def test_the_refusal_asks_bumblebee_about_this_user_and_this_task(self):
		flagged = [{"action": "Confirm", "requireDigitalSignature": "true"}]
		signature_status = MagicMock(return_value="required")
		with patch.object(task_actions.frappe, "get_attr", return_value=signature_status), self.assertRaises(
			frappe.ValidationError
		):
			task_actions.require_signature_given(
				frappe._dict(context_doctype="ToDo", context_docname="TD-1"),
				frappe._dict(task_actions=json.dumps(flagged), started_at=STARTED_AT),
				"Confirm",
				"user@example.com",
			)

		signature_status.assert_called_once_with("ToDo", "TD-1", "user@example.com", "Confirm", STARTED_AT)

	def test_a_flagged_action_completes_once_the_user_has_signed(self):
		_status, job = self._complete([{"action": "Confirm", "requireDigitalSignature": "true"}], "given")

		job.assert_called_once()

	def test_a_flagged_action_completes_for_a_user_dss_does_not_apply_to(self):
		_status, job = self._complete([{"action": "Confirm", "requireDigitalSignature": "true"}], "not required")

		job.assert_called_once()

	def test_an_unflagged_action_never_asks_bumblebee(self):
		status, job = self._complete([{"action": "Confirm"}], "required")

		status.assert_not_called()
		job.assert_called_once()

	def test_only_the_submitted_action_is_checked(self):
		actions = [{"action": "Approve", "requireDigitalSignature": "true"}, {"action": "Reject"}]
		status, job = self._complete(actions, "required", action="Reject")

		status.assert_not_called()
		job.assert_called_once()

	def test_a_flagged_action_completes_on_a_site_without_bumblebee(self):
		status, job = self._complete([{"action": "Confirm", "requireDigitalSignature": "true"}], "required", installed=False)

		status.assert_not_called()
		job.assert_called_once()
