# Copyright (c) 2026, one-fm and contributors
"""Access controls on the inbound Google Chat entry: token, sender, space type and agent role gate."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import google_chat_inbound as inbound

AGENT = "AI Onboarding Officer"
ROLE = "Google Chat Test Role"
OTHER_ROLE = "Google Chat Other Role"
INSIDER = "gchat-insider@example.com"
OUTSIDER = "gchat-outsider@example.com"
DISABLED = "gchat-disabled@example.com"
AUDIENCE = "1234567890"


def make_user(email, roles, enabled=1):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True)
	user = frappe.get_doc(
		{"doctype": "User", "email": email, "first_name": "Chat", "enabled": enabled, "send_welcome_email": 0}
	)
	for role in roles:
		user.append("roles", {"role": role})
	user.insert(ignore_permissions=True)


def chat_event(email, space_type="DM", sender_type="HUMAN", text="hello"):
	return {
		"type": "MESSAGE",
		"space": {"name": "spaces/AAAA", "type": space_type},
		"message": {"text": text, "sender": {"email": email, "type": sender_type}},
	}


class TestGoogleChatInbound(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for role in (ROLE, OTHER_ROLE):
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role}).insert(ignore_permissions=True)
		make_user(INSIDER, [ROLE])
		make_user(OUTSIDER, [OTHER_ROLE])
		make_user(DISABLED, [ROLE], enabled=0)

	def setUp(self):
		frappe.local.conf.google_chat_audience = AUDIENCE
		frappe.local.conf.google_chat_agent = AGENT

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.google_chat_verified = False

	def run_event(self, event, roles=(ROLE,)):
		"""Run with the agent limited to roles; return the reply and the open_conversation mock."""
		with (
			patch("processa.api.a2a.allowed_roles_for", return_value=set(roles)),
			patch.object(inbound, "open_conversation") as opened,
		):
			return inbound.process_event(event), opened

	def test_missing_or_malformed_token_is_refused(self):
		for header in (None, "", "Bearer", "Basic abc", "token-only"):
			with self.assertRaises(frappe.PermissionError):
				inbound.verify_token(header)

	def test_unconfigured_audience_is_refused(self):
		frappe.local.conf.google_chat_audience = ""
		with self.assertRaises(frappe.PermissionError):
			inbound.verify_token("Bearer token")

	def test_token_google_rejects_is_refused(self):
		with patch.object(inbound.id_token, "verify_token", side_effect=ValueError("bad signature")):
			with self.assertRaises(frappe.PermissionError):
				inbound.verify_token("Bearer token")

	def test_token_from_another_issuer_is_refused(self):
		with patch.object(inbound.id_token, "verify_token", return_value={"iss": "someone@else.com"}):
			with self.assertRaises(frappe.PermissionError):
				inbound.verify_token("Bearer token")

	def test_hook_ignores_other_paths(self):
		with patch.object(inbound.frappe, "request", SimpleNamespace(path="/api/method/ping", headers={})):
			with patch.object(inbound, "verify_token") as verified:
				inbound.authenticate_chat_call()
		verified.assert_not_called()
		self.assertEqual(frappe.session.user, "Administrator")

	def test_hook_refuses_a_bad_token_on_the_handler_path(self):
		request = SimpleNamespace(path=inbound.HANDLER_PATH, headers={"Authorization": "Bearer token"})
		with patch.object(inbound.frappe, "request", request), patch.object(
			inbound.id_token, "verify_token", side_effect=ValueError("bad")
		):
			with self.assertRaises(frappe.PermissionError):
				inbound.authenticate_chat_call()

	def test_hook_runs_a_verified_call_as_the_gateway_user(self):
		request = SimpleNamespace(path=inbound.HANDLER_PATH, headers={"Authorization": "Bearer token"})
		with patch.object(inbound.frappe, "request", request), patch.object(
			inbound, "verify_token", return_value={}
		):
			inbound.authenticate_chat_call()
		self.assertEqual(frappe.session.user, inbound.GATEWAY_USER)
		self.assertTrue(frappe.local.google_chat_verified)

	def test_allowed_user_reaches_the_agent(self):
		reply, opened = self.run_event(chat_event(INSIDER, text="status of ONB-1"))
		opened.assert_called_once_with(AGENT, INSIDER, "spaces/AAAA", "status of ONB-1")
		self.assertIn("Received", reply["text"])

	def test_user_without_the_agent_role_is_refused(self):
		reply, opened = self.run_event(chat_event(OUTSIDER))
		opened.assert_not_called()
		self.assertIn("do not have access", reply["text"])

	def test_unknown_email_is_refused_and_no_user_is_created(self):
		reply, opened = self.run_event(chat_event("nobody-here@example.com"))
		opened.assert_not_called()
		self.assertFalse(frappe.db.exists("User", "nobody-here@example.com"))

	def test_disabled_user_is_refused(self):
		_reply, opened = self.run_event(chat_event(DISABLED))
		opened.assert_not_called()

	def test_administrator_email_is_never_mapped(self):
		admin_email = frappe.db.get_value("User", "Administrator", "email")
		self.assertIsNone(inbound.user_for_email(admin_email))

	def test_shared_space_is_refused(self):
		_reply, opened = self.run_event(chat_event(INSIDER, space_type="ROOM"))
		opened.assert_not_called()

	def test_bot_sender_is_refused(self):
		_reply, opened = self.run_event(chat_event(INSIDER, sender_type="BOT"))
		opened.assert_not_called()

	def test_agent_not_configured_is_refused(self):
		frappe.local.conf.google_chat_agent = ""
		_reply, opened = self.run_event(chat_event(INSIDER))
		opened.assert_not_called()

	def test_empty_role_list_lets_everyone_in(self):
		_reply, opened = self.run_event(chat_event(OUTSIDER), roles=())
		opened.assert_called_once()

	def test_agent_answer_on_a_google_chat_conversation_is_queued_for_the_space(self):
		doc = SimpleNamespace(message_type="Bot", conversation="CONV-1", text="Two onboardings are open.")
		with (
			patch.object(inbound.frappe.db, "get_value", return_value="Google Chat spaces/AAAA"),
			patch.object(inbound.frappe, "enqueue") as queued,
		):
			inbound.send_reply_to_chat(doc)
		self.assertEqual(queued.call_args.kwargs["space"], "spaces/AAAA")
		self.assertEqual(queued.call_args.kwargs["text"], "Two onboardings are open.")

	def test_other_messages_are_not_sent_to_google_chat(self):
		cases = (
			(SimpleNamespace(message_type="User", conversation="C", text="hi"), "Google Chat spaces/AAAA"),
			(SimpleNamespace(message_type="Bot", conversation="C", text="hi"), "Onboard Employee EMP-ONB-1"),
		)
		for doc, title in cases:
			with (
				patch.object(inbound.frappe.db, "get_value", return_value=title),
				patch.object(inbound.frappe, "enqueue") as queued,
			):
				inbound.send_reply_to_chat(doc)
			queued.assert_not_called()

	def test_post_to_space_without_credentials_fails(self):
		settings = SimpleNamespace(get_password=lambda *a, **k: "")
		with patch.object(inbound.frappe, "get_cached_doc", return_value=settings):
			with self.assertRaises(frappe.ValidationError):
				inbound.post_to_space("spaces/AAAA", "hello")

	def test_post_to_space_posts_the_text_to_that_space(self):
		settings = SimpleNamespace(get_password=lambda *a, **k: "{}")
		creds = SimpleNamespace(token="tok", refresh=lambda request: None)
		with (
			patch.object(inbound.frappe, "get_cached_doc", return_value=settings),
			patch("google.oauth2.service_account.Credentials.from_service_account_info", return_value=creds),
			patch.object(inbound.requests, "post") as post,
		):
			inbound.post_to_space("spaces/AAAA", "hello")
		self.assertEqual(post.call_args.args[0], "https://chat.googleapis.com/v1/spaces/AAAA/messages")
		self.assertEqual(post.call_args.kwargs["json"], {"text": "hello"})

	def test_delivery_fails_loudly_when_the_agent_is_not_running(self):
		with self.assertRaises(frappe.ValidationError):
			inbound.deliver_to_agent("no-such-conversation", INSIDER, "hi", "MSG-1")
