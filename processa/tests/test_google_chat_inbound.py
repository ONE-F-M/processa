# Copyright (c) 2026, one-fm and contributors
"""Inbound Google Chat call: token check, auth hook, sender mapping and the map trigger."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import google_chat_inbound as inbound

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
	user.insert()


def chat_event(email, space_type="DM", sender_type="HUMAN", text="hello"):
	message = {
		"name": "spaces/AAAA/messages/BBBB",
		"text": text,
		"sender": {"email": email, "type": sender_type},
		"space": {"name": "spaces/AAAA", "type": space_type},
	}
	return {"chat": {"messagePayload": {"message": message}}}


def reply_text(reply):
	return reply["hostAppDataAction"]["chatDataAction"]["createMessageAction"]["message"]["text"]


class TestGoogleChatInbound(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for role in (ROLE, OTHER_ROLE):
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role}).insert()
		make_user(INSIDER, [ROLE])
		make_user(OUTSIDER, [OTHER_ROLE])
		make_user(DISABLED, [ROLE], enabled=0)

	def setUp(self):
		frappe.db.set_single_value("Processa Settings", "google_chat_audience", AUDIENCE)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.google_chat_verified = False

	def test_missing_or_malformed_token_is_refused(self):
		for header in (None, "", "Bearer", "Basic abc", "token-only"):
			with self.assertRaises(frappe.PermissionError):
				inbound.verify_token(header)

	def test_unconfigured_audience_is_refused(self):
		frappe.db.set_single_value("Processa Settings", "google_chat_audience", "")
		with self.assertRaises(frappe.PermissionError):
			inbound.verify_token("Bearer token")

	def test_token_google_rejects_is_refused(self):
		with patch.object(inbound.id_token, "verify_oauth2_token", side_effect=ValueError("bad signature")):
			with self.assertRaises(frappe.PermissionError):
				inbound.verify_token("Bearer token")

	def test_token_from_another_account_is_refused(self):
		for claims in (
			{"email": "someone@else.com", "email_verified": True},
			{"email": "service-1" + inbound.ADDON_SERVICE_ACCOUNT_SUFFIX, "email_verified": False},
		):
			with patch.object(inbound.id_token, "verify_oauth2_token", return_value=claims):
				with self.assertRaises(frappe.PermissionError):
					inbound.verify_token("Bearer token")

	def test_add_on_token_for_our_url_is_accepted(self):
		claims = {"email": "service-1" + inbound.ADDON_SERVICE_ACCOUNT_SUFFIX, "email_verified": True}
		with patch.object(inbound.id_token, "verify_oauth2_token", return_value=claims) as verify:
			self.assertEqual(inbound.verify_token("Bearer token"), claims)
		self.assertEqual(verify.call_args.kwargs["audience"], AUDIENCE)

	def test_hook_ignores_other_paths(self):
		with patch.object(inbound.frappe, "request", SimpleNamespace(path="/api/method/ping", headers={})):
			with patch.object(inbound, "verify_token") as verified:
				inbound.authenticate_chat_call()
		verified.assert_not_called()
		self.assertEqual(frappe.session.user, "Administrator")

	def test_hook_refuses_a_bad_token_on_the_handler_path(self):
		request = SimpleNamespace(path=inbound.HANDLER_PATH, headers={"Authorization": "Bearer token"})
		with patch.object(inbound.frappe, "request", request), patch.object(
			inbound.id_token, "verify_oauth2_token", side_effect=ValueError("bad")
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

	def test_call_the_hook_did_not_verify_is_refused(self):
		frappe.local.google_chat_verified = False
		with self.assertRaises(frappe.PermissionError):
			inbound.handle_event()

	def test_trigger_runs_the_map_as_the_given_user(self):
		starting = "processa.processa_engine.instances.starting"
		with patch(f"{starting}._models_listening_for", return_value=["Some Map"]), patch(
			f"{starting}.frappe.enqueue"
		) as enqueue:
			from processa.processa_engine.instances.starting import trigger_process_by_message

			trigger_process_by_message("Msg", "{}", "User", INSIDER, run_as_user=INSIDER)
			trigger_process_by_message("Msg", "{}", "User", INSIDER)
		self.assertEqual(enqueue.call_args_list[0].kwargs["run_as_user"], INSIDER)
		self.assertEqual(enqueue.call_args_list[1].kwargs["run_as_user"], frappe.session.user)

	def test_known_user_starts_the_intake_map_as_that_user(self):
		with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
			reply = inbound.start_intake(chat_event(INSIDER, text="status of ONB-1"))
		message, payload, doctype, name = trigger.call_args.args
		self.assertEqual((message, doctype, name), (inbound.INTAKE_MESSAGE, "User", INSIDER))
		self.assertEqual(trigger.call_args.kwargs, {"run_as_user": INSIDER})
		self.assertEqual(frappe.parse_json(payload)["text"], "status of ONB-1")
		self.assertEqual(frappe.parse_json(payload)["space"], "spaces/AAAA")
		self.assertEqual(frappe.parse_json(payload)["google_message"], "spaces/AAAA/messages/BBBB")
		self.assertEqual(reply, {})

	def test_session_thread_is_passed_only_when_sessions_are_on(self):
		thread = {"name": "spaces/AAAA/threads/CCCC"}
		for state, expected in (("THREAD", thread["name"]), ("", "")):
			event = chat_event(INSIDER)
			message = event["chat"]["messagePayload"]["message"]
			message["thread"] = thread
			message["space"]["sessionState"] = state
			with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
				inbound.start_intake(event)
			self.assertEqual(frappe.parse_json(trigger.call_args.args[1])["thread"], expected)

	def test_a_message_in_a_space_keeps_its_thread(self):
		thread = "spaces/AAAA/threads/CCCC"
		for space_type, expected in (("SPACE", thread), ("ROOM", thread), ("GROUP_CHAT", thread), ("DM", "")):
			event = chat_event(INSIDER, space_type=space_type)
			event["chat"]["messagePayload"]["message"]["thread"] = {"name": thread}
			with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
				inbound.start_intake(event)
			self.assertEqual(frappe.parse_json(trigger.call_args.args[1])["thread"], expected)

	def test_the_picked_app_command_is_passed_on(self):
		slash = chat_event(INSIDER, text="/docu build a form")
		slash["chat"]["messagePayload"]["message"]["slashCommand"] = {"commandId": 2}
		slash["chat"]["messagePayload"]["message"]["argumentText"] = " build a form"
		picked = chat_event(INSIDER, text="check this")["chat"]["messagePayload"]["message"]
		addon = {"chat": {"appCommandPayload": {"appCommandMetadata": {"appCommandId": 3}, "message": picked}}}
		cases = ((slash, "2", "build a form"), (addon, "3", "check this"), (chat_event(INSIDER), "", "hello"))
		for event, expected, text in cases:
			with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
				inbound.start_intake(event)
			payload = frappe.parse_json(trigger.call_args.args[1])
			self.assertEqual((payload["command"], payload["text"]), (expected, text))

	def test_unknown_email_is_refused_and_no_user_is_created(self):
		with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
			reply = inbound.start_intake(chat_event("nobody-here@example.com"))
		trigger.assert_not_called()
		self.assertIn("do not have access", reply_text(reply))
		self.assertFalse(frappe.db.exists("User", "nobody-here@example.com"))

	def test_disabled_user_is_refused(self):
		with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
			inbound.start_intake(chat_event(DISABLED))
		trigger.assert_not_called()

	def test_administrator_email_is_never_mapped(self):
		admin_email = frappe.db.get_value("User", "Administrator", "email")
		self.assertIsNone(inbound.user_for_email(admin_email))

	def test_events_that_are_not_messages_start_nothing(self):
		with patch("processa.processa_engine.instances.starting.trigger_process_by_message") as trigger:
			reply = inbound.start_intake({"chat": {"addedToSpacePayload": {}}})
		trigger.assert_not_called()
		self.assertEqual(reply, {})
