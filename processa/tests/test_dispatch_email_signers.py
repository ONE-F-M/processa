"""Tests for signer recipients and file attachments in dispatch_email.

Run with: bench --site SITE run-tests --app processa --module processa.tests.test_dispatch_email_signers
"""

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.compiler.deploy_warnings import email_setting_gaps
from processa.processa_engine.dispatch.email import dispatch_email


def _instance(owner):
	return frappe._dict(
		name="INST-SIGN",
		doctype="BPMN Process Instance",
		initiated_by=owner,
		context_doctype=None,
		context_docname=None,
	)


def _cfg(**extra):
	return {"emailSigners": "signer", "emailSubject": "Hello {{ recipient_user }}", "emailBody": "x", **extra}


def _file(content):
	return frappe.get_doc(
		{"doctype": "File", "file_name": "signed.txt", "content": content, "is_private": 1}
	).insert()


class TestDispatchEmailSigners(FrappeTestCase):
	def _run(self, cfg, owner="Administrator", task_data=None):
		with (
			patch(
				"processa.processa_engine.notifications.composer.compose_and_send_info_email", return_value=""
			) as amp,
			patch("processa.processa_engine.notifications.composer.frappe.sendmail") as sendmail,
			patch(
				"processa.processa_engine.dispatch.email._signer_addresses",
				return_value=["signer@one-fm.com"],
			),
		):
			dispatch_email(_instance(owner), frappe._dict(data=task_data or {}), cfg)
		self.amp = amp
		return sendmail

	def test_the_initiator_gets_a_copy_apart_from_the_other_recipients(self):
		calls = self._run(_cfg(emailTo="to@one-fm.com"), owner="a@one-fm.com").call_args_list
		self.assertEqual([c.kwargs["recipients"] for c in calls], [["to@one-fm.com"], ["signer@one-fm.com"]])
		self.assertEqual([c.kwargs["subject"] for c in calls], ["Hello ", "Hello a@one-fm.com"])

	def test_the_file_named_by_the_process_variable_is_attached(self):
		file = _file("signed by a test")
		cfg = _cfg(emailFileVariable="signed_file", emailFileName="{{ recipient_user }}.txt")
		kwargs = self._run(cfg, owner=file.owner, task_data={"signed_file": file.name}).call_args.kwargs
		self.assertEqual(kwargs["attachments"][0]["fname"], "Administrator.txt")
		self.amp.assert_not_called()

	def test_another_users_file_is_refused(self):
		file = _file("someone else's file")
		cfg = _cfg(emailFileVariable="signed_file")
		with self.assertRaises(frappe.PermissionError):
			self._run(cfg, owner="a@one-fm.com", task_data={"signed_file": file.name})

	def test_a_missing_file_sends_nothing(self):
		with self.assertRaises(frappe.ValidationError):
			self._run(_cfg(emailFileVariable="signed_file"))

	def test_signers_count_as_recipients_in_the_deploy_check(self):
		cfg = {"serviceType": "send_email", "emailSigners": "signer", "emailSubject": "s", "emailBody": "b"}
		self.assertEqual(email_setting_gaps({"send": cfg}, {}), [])
