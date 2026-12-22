# Copyright (c) 2026, one-fm and contributors
"""Docu thread history: each chat is its own thread on a DocType and only its owner reads it."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import (
	create_conversation,
	save_bot_message,
	save_user_message,
)
from processa.api import agui, docu_threads

OWNER = "docu.threads.owner@example.com"
OTHER = "docu.threads.other@example.com"
FORM_A = "Docu Thread Probe A"
FORM_B = "Docu Thread Probe B"
MODE = "Docu"


def _make_user(email: str) -> None:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Docu Probe", "send_welcome_email": 0}
		).insert(ignore_permissions=True)  # test fixture: a probe user created as Administrator


class TestDocuThreads(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for email in (OWNER, OTHER):
			if frappe.db.exists("User", email):
				frappe.delete_doc(
					"User",
					email,
					ignore_permissions=True,  # test cleanup of probe users
					force=True,
				)
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		_make_user(OWNER)
		_make_user(OTHER)
		mode = patch.object(docu_threads, "docu_mode", return_value=MODE)
		mode.start()
		self.addCleanup(mode.stop)
		self.threads = []
		self.addCleanup(self.remove_threads)

	def remove_threads(self):
		"""Saving a message commits, so the probe threads are deleted rather than rolled back."""
		frappe.set_user("Administrator")
		for name in self.threads:
			frappe.db.delete("Chat Message", {"conversation": name})
			frappe.db.delete("Chat Participant", {"parent": name})
			frappe.db.delete("Chat Conversation", {"name": name})
		frappe.db.commit()

	def make_thread(self, user, first="hello", doctype=FORM_A, mode=MODE):
		frappe.set_user(user)
		name = create_conversation(mode, first, user, commit=False)
		agui._link_to_doctype(name, "docu_agent", {"doctype": doctype})
		save_user_message(name, first)
		self.threads.append(name)
		return name

	def list_as(self, user, doctype=FORM_A, **kwargs):
		frappe.set_user(user)
		return docu_threads.list_threads(doctype, **kwargs)

	def test_a_new_docu_chat_is_linked_to_its_user_and_doctype(self):
		name = self.make_thread(OWNER)
		row = frappe.db.get_value("Chat Conversation", name, ["owner", "reference_doctype"], as_dict=True)
		self.assertEqual((row.owner, row.reference_doctype), (OWNER, FORM_A))

	def test_another_agent_or_a_turn_without_a_doctype_is_not_linked(self):
		frappe.set_user(OWNER)
		plain = create_conversation(MODE, "plain", OWNER, commit=False)
		logix = create_conversation("Logix", "logix", OWNER, commit=False)
		self.threads += [plain, logix]
		for context in (
			{},
			{"doctype": ""},
			{"doctype": "   "},
			{"doctype": ["x"]},
			{"doctype": "x" * 141},
			None,
		):
			self.assertFalse(agui._link_to_doctype(plain, "docu_agent", context))
		self.assertFalse(agui._link_to_doctype(logix, "logix_agent", {"doctype": FORM_A}))
		for name in (plain, logix):
			self.assertIsNone(frappe.db.get_value("Chat Conversation", name, "reference_doctype"))

	def test_the_list_has_the_latest_activity_first_with_dates_and_label(self):
		older = self.make_thread(OWNER, "Older thread")
		newer = self.make_thread(OWNER, "Newer thread")
		frappe.db.set_value("Chat Conversation", older, "last_updated", "2026-01-01 09:00:00")
		frappe.db.set_value("Chat Conversation", newer, "last_updated", "2026-01-02 09:00:00")

		rows = self.list_as(OWNER)

		self.assertEqual([r["name"] for r in rows], [newer, older])
		self.assertEqual(rows[0]["title"], "Newer thread")
		self.assertEqual(rows[0]["first_message"], "")  # the title already is the opening message
		self.assertTrue(rows[0]["started"])
		self.assertEqual(rows[0]["last_activity"], "2026-01-02 09:00:00")

	def test_an_untitled_thread_is_labelled_with_its_first_message(self):
		name = self.make_thread(OWNER, "Add a status field")
		frappe.db.set_value("Chat Conversation", name, "title", "New chat")
		save_user_message(name, "A later message")

		self.assertEqual(self.list_as(OWNER)[0]["first_message"], "Add a status field")

	def test_the_list_pages(self):
		names = [self.make_thread(OWNER, f"thread {i}") for i in range(3)]
		for i, name in enumerate(names):
			frappe.db.set_value("Chat Conversation", name, "last_updated", f"2026-01-0{i + 1} 09:00:00")

		first = self.list_as(OWNER, page_length=2)
		second = self.list_as(OWNER, start=2, page_length=2)

		self.assertEqual([r["name"] for r in first + second], names[::-1])
		self.assertEqual(len(second), 1)

	def test_threads_of_one_doctype_never_show_on_another(self):
		on_a = self.make_thread(OWNER, "About A")
		on_b = self.make_thread(OWNER, "About B", doctype=FORM_B)

		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [on_a])
		self.assertEqual([r["name"] for r in self.list_as(OWNER, FORM_B)], [on_b])

	def test_a_user_sees_only_their_own_threads_and_cannot_read_anothers(self):
		mine = self.make_thread(OWNER, "Mine")
		theirs = self.make_thread(OTHER, "Theirs")

		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [mine])
		self.assertEqual([r["name"] for r in self.list_as(OTHER)], [theirs])
		frappe.set_user(OWNER)
		self.assertEqual(agui.conversation_history(theirs), [])

	def test_only_docu_conversations_are_listed(self):
		docu = self.make_thread(OWNER, "Docu one")
		self.make_thread(OWNER, "Not Docu", mode="Lumina")

		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [docu])

	def test_eval_conversations_are_not_listed(self):
		name = self.make_thread(OWNER)
		frappe.db.set_value("Chat Conversation", name, "is_eval", 1)

		self.assertEqual(self.list_as(OWNER), [])

	def test_a_thread_reopens_with_every_message_timestamped_in_date_order(self):
		thread = self.make_thread(OWNER, "Question")
		save_bot_message(thread, "Answer")
		save_user_message(thread, "Follow up")
		for text, when in (("Question", "10:00"), ("Answer", "10:05"), ("Follow up", "10:10")):
			frappe.db.set_value(
				"Chat Message", {"conversation": thread, "text": text}, "creation", f"2026-01-01 {when}:00"
			)

		frappe.set_user(OWNER)
		messages = agui.conversation_history(thread)

		self.assertEqual([m["content"] for m in messages], ["Question", "Answer", "Follow up"])
		self.assertTrue(all(m["timestamp"] for m in messages))

	def test_a_doctype_with_no_threads_or_no_name_lists_empty(self):
		self.assertEqual(self.list_as(OWNER, "Docu Thread Probe Empty"), [])
		self.assertEqual(self.list_as(OWNER, ""), [])
		self.assertEqual(self.list_as(OWNER, "x" * 141), [])

	def test_a_guest_cannot_list(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			docu_threads.list_threads(FORM_A)

	def test_a_turn_continues_only_the_users_own_docu_conversation(self):
		mine = self.make_thread(OWNER, "Mine")
		lumina = self.make_thread(OWNER, "Lumina", mode="Lumina")

		frappe.set_user(OWNER)
		self.assertFalse(agui._not_this_docu_thread(mine, "docu_agent", {"doctype": FORM_A}))
		self.assertTrue(agui._not_this_docu_thread(lumina, "docu_agent", {"doctype": FORM_A}))
		self.assertTrue(agui._not_this_docu_thread("no-such-conversation", "docu_agent", {}))
		self.assertFalse(agui._not_this_docu_thread(lumina, "logix_agent", {}))
		frappe.set_user(OTHER)
		self.assertTrue(agui._not_this_docu_thread(mine, "docu_agent", {"doctype": FORM_A}))

	def test_a_thread_started_before_the_doctype_had_a_name_takes_the_name(self):
		frappe.set_user(OWNER)
		name = create_conversation(MODE, "Make me a vehicle log", OWNER, commit=False)
		self.threads.append(name)
		self.assertFalse(agui._link_to_doctype(name, "docu_agent", {"doctype": ""}))
		self.assertFalse(agui._not_this_docu_thread(name, "docu_agent", {"doctype": FORM_A}))

		self.assertTrue(agui._link_to_doctype(name, "docu_agent", {"doctype": FORM_A}))
		self.assertFalse(agui._link_to_doctype(name, "docu_agent", {"doctype": FORM_A}))
		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [name])

	def test_a_renamed_doctype_keeps_its_thread(self):
		name = self.make_thread(OWNER, "Rename me")

		frappe.set_user(OWNER)
		self.assertFalse(agui._not_this_docu_thread(name, "docu_agent", {"doctype": FORM_B}))
		self.assertTrue(agui._link_to_doctype(name, "docu_agent", {"doctype": FORM_B}))
		self.assertEqual(self.list_as(OWNER), [])
		self.assertEqual([r["name"] for r in self.list_as(OWNER, FORM_B)], [name])
