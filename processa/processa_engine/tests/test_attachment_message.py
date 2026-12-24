# Copyright (c) 2026, one-fm and contributors
"""A file attached to a document reaches the running instance of that document, or of its open ToDo, as a message."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import triggers


def make_file(attached_to_doctype="ToDo", attached_to_name="t1"):
	return frappe._dict(
		name="f1", file_name="report.pdf", attached_to_doctype=attached_to_doctype, attached_to_name=attached_to_name
	)


def fake_get_all(instances=None, todos=None):
	"""Answer the ToDo query with todos and the instance query with the instances of the asked context."""

	def get_all(doctype, filters=None, pluck=None):
		if doctype == "ToDo":
			return todos or []
		return (instances or {}).get((filters["context_doctype"], filters["context_docname"]), [])

	return get_all


def fake_instance(caught=True):
	instance = MagicMock()
	instance.flags = {"bpmn_message_caught": caught}
	return instance


class TestAttachmentMessage(FrappeTestCase):
	def test_file_on_a_todo_reaches_the_instance_of_that_todo(self):
		instance = fake_instance()
		get_all = fake_get_all(instances={("ToDo", "t1"): ["i1"]})
		with patch("frappe.get_all", get_all), patch("frappe.get_doc", return_value=instance):
			delivered = triggers.send_attachment_message(make_file())

		self.assertEqual(delivered, ["i1"])
		message = instance.receive_message.call_args.kwargs
		self.assertEqual(message["message_name"], triggers.ATTACHMENT_MESSAGE)
		self.assertEqual(message["payload"]["file_name"], "report.pdf")

	def test_file_on_a_document_reaches_the_instance_of_its_open_todo(self):
		instance = fake_instance()
		get_all = fake_get_all(instances={("ToDo", "t9"): ["i9"]}, todos=["t9"])
		with patch("frappe.get_all", get_all), patch("frappe.get_doc", return_value=instance):
			delivered = triggers.send_attachment_message(make_file("Job Offer", "HR-OFF-1"))

		self.assertEqual(delivered, ["i9"])

	def test_file_on_a_document_nothing_waits_on_delivers_nothing(self):
		with patch("frappe.get_all", fake_get_all()), patch("frappe.get_doc") as get_doc:
			delivered = triggers.send_attachment_message(make_file("Preparation", "PRE-1"))

		self.assertEqual(delivered, [])
		get_doc.assert_not_called()

	def test_message_nothing_catches_is_not_reported_as_delivered(self):
		get_all = fake_get_all(instances={("ToDo", "t1"): ["i1"]})
		with patch("frappe.get_all", get_all), patch("frappe.get_doc", return_value=fake_instance(caught=False)):
			self.assertEqual(triggers.send_attachment_message(make_file()), [])

	def test_file_on_an_internal_doctype_is_ignored(self):
		with patch("frappe.get_all") as get_all:
			delivered = triggers.send_attachment_message(make_file("BPMN Process Instance", "i1"))

		self.assertEqual(delivered, [])
		get_all.assert_not_called()

	def test_a_new_file_event_sends_the_message(self):
		with (
			patch.object(triggers, "_find_matching_models", return_value=[]),
			patch.object(triggers, "send_attachment_message") as send,
		):
			file = frappe._dict(doctype="File", name="f1")
			triggers.on_doc_event(file, "after_insert")

		send.assert_called_once_with(file)
