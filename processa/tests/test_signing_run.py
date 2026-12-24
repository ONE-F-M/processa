# Copyright (c) 2026, one-fm and contributors
"""Who may start a signing run and read it, and how the map's assignee and variables are resolved."""

import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import assignment
from processa.processa_engine.instances import signing

FLAGGED = [{"action": "Confirm", "requireDigitalSignature": "true"}, {"action": "Reject"}]


class TestStartSigning(FrappeTestCase):
	def setUp(self):
		row = frappe._dict(task_id="t1", status="Waiting", task_actions=json.dumps(FLAGGED))
		self.instance = MagicMock(context_doctype="ToDo", context_docname="TD-1", active_tasks=[row])

	def _start(self, action: str = "Confirm", reason: str | None = None, task_id: str = "t1"):
		"""Start signing on the one-task instance; self.start is the start_process mock."""
		with (
			patch.object(signing.frappe, "get_doc", return_value=self.instance),
			patch.object(signing.task_actions, "task_authorization", return_value=(reason, None)),
			patch.object(signing.starting, "start_process", return_value={"instance": "RUN-1"}) as self.start,
			patch.object(signing, "signing_state", return_value={"run": "RUN-1"}),
		):
			return signing.start_signing("INST-1", task_id, action)

	def test_a_user_who_may_not_complete_the_task_cannot_start_signing(self):
		with self.assertRaises(frappe.PermissionError):
			self._start(reason="This task is assigned to someone else.")

		self.start.assert_not_called()

	def test_a_task_that_is_not_waiting_cannot_be_signed(self):
		with self.assertRaises(frappe.ValidationError):
			self._start(task_id="gone")

		self.start.assert_not_called()

	def test_an_action_the_map_does_not_flag_cannot_be_signed(self):
		with self.assertRaises(frappe.ValidationError):
			self._start(action="Reject")

		self.start.assert_not_called()

	def test_a_flagged_action_starts_the_signing_map_for_the_task(self):
		self._start()

		model, doctype, docname, data = self.start.call_args.args
		self.assertEqual((model, doctype, docname), (signing.SIGNING_MODEL, "ToDo", "TD-1"))
		self.assertEqual(
			json.loads(data),
			{"parent_instance": "INST-1", "parent_task_id": "t1", "signing_action": "Confirm"},
		)


class TestSigningState(FrappeTestCase):
	def _assert_refused(self, owner):
		with (
			patch.object(signing.frappe.db, "get_value", return_value=owner),
			patch.object(signing, "refresh_timer_tasks") as refresh,
			self.assertRaises(frappe.PermissionError),
		):
			signing.signing_state("RUN-1")

		refresh.assert_not_called()

	def test_another_users_run_is_not_readable(self):
		self._assert_refused(
			frappe._dict(process_model=signing.SIGNING_MODEL, initiated_by="other@example.com")
		)

	def test_a_run_of_another_process_is_not_readable(self):
		self._assert_refused(frappe._dict(process_model="Leave Approval", initiated_by=frappe.session.user))

	def test_a_missing_run_is_not_readable(self):
		self._assert_refused(None)


class TestRunVariables(FrappeTestCase):
	def test_later_tasks_override_earlier_ones_whatever_order_they_are_stored_in(self):
		tasks = {
			"b": {"last_state_change": 2, "delta": {"updates": {"signature_status": "Success"}}},
			"a": {"last_state_change": 1, "data": {"signature_status": None, "message": "waiting"}},
		}
		instance = frappe._dict(workflow_state=json.dumps({"tasks": tasks}))

		self.assertEqual(
			signing._run_variables(instance), {"signature_status": "Success", "message": "waiting"}
		)


class TestInitiatorAssignment(FrappeTestCase):
	def test_an_initiator_task_goes_to_whoever_started_the_instance(self):
		task = MagicMock()
		task.task_spec.bpmn_id = "Consent"
		instance = MagicMock(
			initiated_by="signer@example.com",
			_user_task_extensions={"Consent": {"assigneeMode": "Initiator"}},
		)

		self.assertEqual(assignment.resolve_assignment(instance, task), "signer@example.com")
