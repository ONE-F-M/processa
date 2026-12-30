# Copyright (c) 2026, one-fm and contributors
"""A User Task set to Initiator goes to whoever started the instance."""

from unittest.mock import MagicMock

from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import assignment


class TestInitiatorAssignment(FrappeTestCase):
	def test_an_initiator_task_goes_to_whoever_started_the_instance(self):
		task = MagicMock()
		task.task_spec.bpmn_id = "Consent"
		instance = MagicMock(
			initiated_by="signer@example.com",
			_user_task_extensions={"Consent": {"assigneeMode": "Initiator"}},
		)

		self.assertEqual(assignment.resolve_assignment(instance, task), "signer@example.com")
