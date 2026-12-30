"""A map that fails while a document is saved logs its halt but leaves no popup message for the save."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import triggers

HALT = "This process could not continue and has been halted due to an internal error."


def _halt(*args, **kwargs):
	frappe.throw(HALT, title="Process Halted")


def _form_check(*args, **kwargs):
	try:
		frappe.throw("Fill the reason before saving.")
	except frappe.ValidationError as exc:
		exc.refused_by_a_step = True
		raise


class TestBackgroundHaltMessage(FrappeTestCase):
	def setUp(self):
		frappe.local.message_log = []
		frappe.flags._bpmn_message_sent = None
		frappe.flags._bpmn_instances_just_started = None
		self.doc = frappe._dict(doctype="ToDo", name="TD-HALT-1")

	def _messages(self):
		return [str(m) for m in frappe.local.message_log]

	def test_failed_start_leaves_no_halt_message(self):
		with (
			patch.object(triggers, "message_start_models", return_value=["ToDo Lifecycle - v3"]),
			patch("processa.processa_engine.instances.starting.start_and_deliver_message", side_effect=_halt),
			patch.object(frappe.db, "exists", return_value=False),
			patch.object(frappe, "get_all", return_value=["INST-1"]),
			patch.object(frappe, "log_error") as log_error,
		):
			result = triggers._start_by_message(self.doc, "ToDo_Edit_Action", {})

		self.assertEqual(result, ["INST-1"])
		self.assertEqual(self._messages(), [])
		log_error.assert_called_once()

	def test_failed_delivery_leaves_no_halt_message(self):
		instance = MagicMock()
		instance.flags = frappe._dict()
		instance.receive_message = MagicMock(side_effect=_halt)
		with (
			patch.object(frappe, "get_all", return_value=["INST-1"]),
			patch.object(frappe, "get_doc", return_value=instance),
			patch.object(triggers, "_start_by_message") as start,
		):
			triggers.maybe_send_message(self.doc, "Edit_Action")

		instance.receive_message.assert_called_once()
		start.assert_called_once()
		self.assertEqual(self._messages(), [])

	def test_form_check_still_shows_and_blocks_the_save(self):
		instance = MagicMock()
		instance.flags = frappe._dict()
		instance.receive_message = MagicMock(side_effect=_form_check)
		with (
			patch.object(frappe, "get_all", return_value=["INST-1"]),
			patch.object(frappe, "get_doc", return_value=instance),
			patch.object(triggers, "_start_by_message"),
		):
			with self.assertRaises(frappe.ValidationError):
				triggers.maybe_send_message(self.doc, "Edit_Action")

		self.assertTrue(any("Fill the reason" in m for m in self._messages()))

	def test_message_before_the_failure_is_kept(self):
		frappe.msgprint("Saved")
		with (
			patch.object(triggers, "message_start_models", return_value=["ToDo Lifecycle - v3"]),
			patch("processa.processa_engine.instances.starting.start_and_deliver_message", side_effect=_halt),
			patch.object(frappe.db, "exists", return_value=False),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(frappe, "log_error"),
		):
			triggers._start_by_message(self.doc, "ToDo_Edit_Action", {})

		messages = self._messages()
		self.assertEqual(len(messages), 1)
		self.assertIn("Saved", messages[0])
