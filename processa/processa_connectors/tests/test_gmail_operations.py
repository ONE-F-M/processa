# Copyright (c) 2026, one-fm and contributors
"""Gmail send_email and save_draft, the subject argument of the Google credentials and the gmail seed patch.

The Google client is a MagicMock and frappe.db is replaced, so no network and no site data are used.
"""

import base64
import email
import unittest
from email import policy
from unittest.mock import MagicMock, patch

import frappe
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from processa.patches.v1_0 import seed_gmail_connector
from processa.processa_connectors.google import common
from processa.processa_connectors.operations import gmail

GET_SERVICE = "processa.processa_connectors.operations.gmail.get_service"
SEND_AS = "sender@one-fm.com"

PARAMS = {
	"sendAs": SEND_AS,
	"to": "a@one-fm.com, b@one-fm.com",
	"subject": "Weekly report",
	"body": "<p>Hello <b>team</b></p>",
}


def decode(raw):
	return email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=policy.default)


def fake_service():
	service = MagicMock()
	users = service.users.return_value
	users.messages.return_value.send.return_value.execute.return_value = {"id": "m1", "threadId": "t1"}
	users.drafts.return_value.create.return_value.execute.return_value = {
		"id": "d1",
		"message": {"id": "m2", "threadId": "t2"},
	}
	return service


def http_error():
	resp = MagicMock(status=403, reason="Forbidden")
	return HttpError(resp, b'{"error": {"message": "Delegation denied for sender"}}')


class TestGmailOperations(unittest.TestCase):
	def setUp(self):
		self.service = fake_service()
		self.users = self.service.users.return_value
		get_service = patch(GET_SERVICE, return_value=self.service)
		self.get_service = get_service.start()
		self.addCleanup(get_service.stop)
		get_value = patch.object(frappe.db, "get_value", return_value=SEND_AS)
		self.get_value = get_value.start()
		self.addCleanup(get_value.stop)

	def test_send_email_sends_once_with_the_message(self):
		result = gmail.send_email(dict(PARAMS), {})

		send = self.users.messages.return_value.send
		send.assert_called_once()
		self.assertEqual(send.call_args.kwargs["userId"], "me")
		message = decode(send.call_args.kwargs["body"]["raw"])
		self.assertEqual(message["To"], "a@one-fm.com, b@one-fm.com")
		self.assertEqual(message["Subject"], "Weekly report")
		self.assertIsNone(message["From"])
		self.assertEqual(message.get_content_type(), "text/html")
		self.assertIn("<p>Hello <b>team</b></p>", message.get_content())
		self.assertEqual(result, {"id": "m1", "threadId": "t1"})
		self.users.drafts.return_value.create.assert_not_called()

	def test_save_draft_creates_one_draft_and_does_not_send(self):
		result = gmail.save_draft(dict(PARAMS), {})

		create = self.users.drafts.return_value.create
		create.assert_called_once()
		self.assertEqual(create.call_args.kwargs["userId"], "me")
		message = decode(create.call_args.kwargs["body"]["message"]["raw"])
		self.assertEqual(message["Subject"], "Weekly report")
		self.assertEqual(result, {"id": "d1", "messageId": "m2"})
		self.users.messages.return_value.send.assert_not_called()

	def test_service_acts_as_the_sender_with_the_compose_scope_only(self):
		gmail.send_email(dict(PARAMS), {})

		self.get_service.assert_called_once_with(
			"gmail",
			"v1",
			scopes=["https://www.googleapis.com/auth/gmail.compose"],
			connector_id="gmail",
			subject=SEND_AS,
		)

	def test_cc_and_bcc_are_in_the_message_only_when_given(self):
		gmail.send_email({**PARAMS, "cc": "c@one-fm.com", "bcc": "d@one-fm.com"}, {})
		with_copies = decode(self.users.messages.return_value.send.call_args.kwargs["body"]["raw"])
		gmail.send_email(dict(PARAMS), {})
		without = decode(self.users.messages.return_value.send.call_args.kwargs["body"]["raw"])

		self.assertEqual(with_copies["Cc"], "c@one-fm.com")
		self.assertEqual(with_copies["Bcc"], "d@one-fm.com")
		self.assertIsNone(without["Cc"])
		self.assertIsNone(without["Bcc"])

	def assert_refused_without_a_google_call(self, handler, params):
		with self.assertRaises(frappe.ValidationError) as caught:
			handler(params, {})
		self.assertIs(type(caught.exception), frappe.ValidationError)
		self.get_service.assert_not_called()

	def test_send_as_empty_is_refused(self):
		for handler in (gmail.send_email, gmail.save_draft):
			self.assert_refused_without_a_google_call(handler, {**PARAMS, "sendAs": " "})

	def test_send_as_that_is_not_an_enabled_user_is_refused(self):
		self.get_value.return_value = None

		for handler in (gmail.send_email, gmail.save_draft):
			self.assert_refused_without_a_google_call(handler, dict(PARAMS))
		self.get_value.assert_called_with("User", {"email": SEND_AS, "enabled": 1}, "name")

	def test_to_empty_is_refused(self):
		for handler in (gmail.send_email, gmail.save_draft):
			self.assert_refused_without_a_google_call(handler, {**PARAMS, "to": ""})

	def test_http_error_becomes_a_validation_error_with_googles_reason(self):
		error = http_error()
		self.users.messages.return_value.send.return_value.execute.side_effect = error

		with self.assertRaises(frappe.ValidationError) as caught:
			gmail.send_email(dict(PARAMS), {})

		self.assertIs(type(caught.exception), frappe.ValidationError)
		self.assertIn("Delegation denied for sender", str(caught.exception))
		self.assertIn("sendEmail", str(caught.exception))
		self.assertNotIn("<HttpError", str(caught.exception))
		self.assertIs(caught.exception.__cause__, error)

	def test_refresh_and_config_errors_become_validation_errors(self):
		for error in (RefreshError("unauthorized_client"), common.GoogleConfigError("no key")):
			self.get_service.side_effect = error
			with self.assertRaises(frappe.ValidationError) as caught:
				gmail.save_draft(dict(PARAMS), {})
			self.assertIs(type(caught.exception), frappe.ValidationError)
			self.assertIn("saveDraft", str(caught.exception))
			self.assertIn(str(error), str(caught.exception))


class TestCredentialsSubject(unittest.TestCase):
	def credentials(self, **kwargs):
		base = MagicMock()
		with (
			patch.object(common, "load_service_account_info", return_value={"k": "v"}),
			patch(
				"google.oauth2.service_account.Credentials.from_service_account_info", return_value=base
			) as build,
		):
			return base, build, common.get_credentials(**kwargs)

	def test_without_subject_the_credentials_are_unchanged(self):
		base, build, result = self.credentials()

		self.assertIs(result, base)
		base.with_subject.assert_not_called()
		self.assertEqual(build.call_args.kwargs["scopes"], common.DEFAULT_SCOPES)

	def test_with_subject_the_credentials_act_as_that_user(self):
		base, _build, result = self.credentials(subject=SEND_AS)

		base.with_subject.assert_called_once_with(SEND_AS)
		self.assertIs(result, base.with_subject.return_value)

	def test_gmail_scope_is_not_a_default_scope(self):
		self.assertNotIn(common.GMAIL_COMPOSE_SCOPE, common.DEFAULT_SCOPES)

	def test_get_service_passes_the_subject_through(self):
		with (
			patch.object(common, "get_credentials", return_value="creds") as creds,
			patch("googleapiclient.discovery.build") as build,
		):
			common.get_service("gmail", "v1", scopes=["s"], connector_id="gmail", subject=SEND_AS)
			common.get_service("docs", "v1")

		self.assertEqual(creds.call_args_list[0].args, (["s"], "gmail", SEND_AS))
		self.assertEqual(creds.call_args_list[1].args, (None, None, None))
		self.assertEqual(build.call_count, 2)


class TestSeedGmailConnector(unittest.TestCase):
	def test_manifest_has_two_python_operations_with_six_fields_each(self):
		manifest = seed_gmail_connector.GMAIL_CONNECTOR
		operations = {op["value"]: op for op in manifest["operations"]}

		self.assertEqual(manifest["connectorId"], "gmail")
		self.assertEqual(manifest["icon"]["color"], "#ea4335")
		self.assertEqual(set(operations), {"sendEmail", "saveDraft"})
		self.assertEqual(
			operations["sendEmail"]["handlerPath"], "processa.processa_connectors.operations.gmail.send_email"
		)
		self.assertEqual(
			operations["saveDraft"]["handlerPath"], "processa.processa_connectors.operations.gmail.save_draft"
		)
		for operation in operations.values():
			self.assertEqual(operation["executionType"], "Python Handler")
			self.assertEqual(
				[f["name"] for f in operation["fields"]], ["sendAs", "to", "subject", "body", "cc", "bcc"]
			)
			handler = operation["handlerPath"].rsplit(".", 1)[1]
			self.assertTrue(callable(getattr(gmail, handler)))

	def test_execute_imports_without_overwrite_and_clears_the_cache(self):
		with (
			patch.object(seed_gmail_connector, "frappe") as site,
			patch("processa.processa_connectors.seed.import_manifest") as import_manifest,
			patch("processa.processa_connectors.manifest.clear_manifest_cache") as clear_cache,
		):
			site.db.table_exists.return_value = True
			seed_gmail_connector.execute()

		import_manifest.assert_called_once_with(seed_gmail_connector.GMAIL_CONNECTOR, overwrite=False)
		clear_cache.assert_called_once()

	def test_execute_returns_early_when_the_connector_table_is_missing(self):
		with (
			patch.object(seed_gmail_connector, "frappe") as site,
			patch("processa.processa_connectors.seed.import_manifest") as import_manifest,
		):
			site.db.table_exists.return_value = False
			seed_gmail_connector.execute()

		import_manifest.assert_not_called()
