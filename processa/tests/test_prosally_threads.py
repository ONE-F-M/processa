# Copyright (c) 2026, one-fm and contributors
"""ProsAlly thread history: each chat is its own thread on a diagram and only its owner reads it."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import (
	create_conversation,
	save_bot_message,
	save_user_message,
)
from processa.api import agui, prosally_chat

PROCESS = "ZzProsAllyThreads Process"
DIAGRAM = "ZzProsAllyThreads Diagram"
OTHER_DIAGRAM = "ZzProsAllyThreads Other"
OWNER = "prosally.threads.owner@example.com"
OTHER = "prosally.threads.other@example.com"
MODE = "ProsAlly"
TURN = {"process_name": PROCESS, "diagram_name": DIAGRAM}


def _make_user(email: str) -> None:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "ProsAlly Probe", "send_welcome_email": 0}
		).insert(ignore_permissions=True)  # test fixture: a probe user created as Administrator


class TestProsAllyThreads(FrappeTestCase):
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
		mode = patch.object(prosally_chat, "prosally_mode", return_value=MODE)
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

	def make_thread(self, user, first="hello", diagram=DIAGRAM, mode=MODE):
		frappe.set_user(user)
		name = create_conversation(mode, first, user, commit=False)
		agui._link_to_diagram(name, "prosally_agent", {"process_name": PROCESS, "diagram_name": diagram})
		save_user_message(name, first)
		self.threads.append(name)
		return name

	def list_as(self, user, diagram=DIAGRAM, **kwargs):
		frappe.set_user(user)
		return prosally_chat.list_threads(PROCESS, diagram, **kwargs)

	def test_a_new_chat_is_linked_to_its_user_and_diagram(self):
		name = self.make_thread(OWNER)
		row = frappe.db.get_value(
			"Chat Conversation", name, ["owner", "process_name", "diagram_name"], as_dict=True
		)
		self.assertEqual((row.owner, row.process_name, row.diagram_name), (OWNER, PROCESS, DIAGRAM))

	def test_a_turn_without_a_diagram_or_for_another_agent_is_not_linked(self):
		frappe.set_user(OWNER)
		plain = create_conversation(MODE, "plain", OWNER, commit=False)
		logix = create_conversation("Logix", "logix", OWNER, commit=False)
		self.threads += [plain, logix]
		for context in (
			{},
			{"process_name": PROCESS},
			{"process_name": PROCESS, "diagram_name": ["x"]},
			None,
		):
			agui._link_to_diagram(plain, "prosally_agent", context)
		agui._link_to_diagram(logix, "logix_agent", TURN)
		for name in (plain, logix):
			self.assertEqual(
				frappe.db.get_value("Chat Conversation", name, ["process_name", "diagram_name"]), (None, None)
			)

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
		name = self.make_thread(OWNER, "Draw the onboarding steps")
		frappe.db.set_value("Chat Conversation", name, "title", "New chat")
		save_user_message(name, "A later message")

		self.assertEqual(self.list_as(OWNER)[0]["first_message"], "Draw the onboarding steps")

	def test_the_list_pages(self):
		names = [self.make_thread(OWNER, f"thread {i}") for i in range(3)]
		for i, name in enumerate(names):
			frappe.db.set_value("Chat Conversation", name, "last_updated", f"2026-01-0{i + 1} 09:00:00")

		first = self.list_as(OWNER, page_length=2)
		second = self.list_as(OWNER, start=2, page_length=2)

		self.assertEqual([r["name"] for r in first + second], names[::-1])
		self.assertEqual(len(second), 1)

	def test_threads_of_one_diagram_never_show_on_another(self):
		here = self.make_thread(OWNER, "Here")
		there = self.make_thread(OWNER, "There", diagram=OTHER_DIAGRAM)

		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [here])
		self.assertEqual([r["name"] for r in self.list_as(OWNER, OTHER_DIAGRAM)], [there])

	def test_a_user_sees_only_their_own_threads_and_cannot_read_anothers(self):
		mine = self.make_thread(OWNER, "Mine")
		theirs = self.make_thread(OTHER, "Theirs")

		self.assertEqual([r["name"] for r in self.list_as(OWNER)], [mine])
		self.assertEqual([r["name"] for r in self.list_as(OTHER)], [theirs])
		frappe.set_user(OWNER)
		self.assertEqual(agui.conversation_history(theirs), [])

	def test_eval_conversations_are_not_listed(self):
		name = self.make_thread(OWNER)
		frappe.db.set_value("Chat Conversation", name, "is_eval", 1)

		self.assertEqual(self.list_as(OWNER), [])

	def test_a_thread_reopens_with_only_its_own_messages_timestamped_in_date_order(self):
		self.make_thread(OWNER, "Another thread")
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

	def test_the_reopened_thread_is_the_one_with_the_latest_activity(self):
		older = self.make_thread(OWNER, "Older")
		newer = self.make_thread(OWNER, "Newer")
		frappe.db.set_value("Chat Conversation", newer, "last_updated", "2026-01-01 09:00:00")
		frappe.db.set_value("Chat Conversation", older, "last_updated", "2026-01-02 09:00:00")

		frappe.set_user(OWNER)
		self.assertEqual(prosally_chat.resume_conversation(PROCESS, DIAGRAM)["conversation"], older)

	def test_no_diagram_lists_empty(self):
		self.assertEqual(self.list_as(OWNER, ""), [])
		self.assertEqual(self.list_as(OWNER, "ZzProsAllyThreads Empty"), [])

	def test_a_guest_cannot_list(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			prosally_chat.list_threads(PROCESS, DIAGRAM)

	def test_a_turn_continues_only_the_users_own_thread_on_this_diagram(self):
		mine = self.make_thread(OWNER, "Mine")
		there = self.make_thread(OWNER, "There", diagram=OTHER_DIAGRAM)
		lumina = self.make_thread(OWNER, "Lumina", mode="Lumina")

		frappe.set_user(OWNER)
		self.assertFalse(agui._not_this_prosally_thread(mine, "prosally_agent", TURN))
		self.assertFalse(
			agui._not_this_prosally_thread(mine, "prosally_agent", {})
		)  # One AI sends no diagram
		self.assertTrue(agui._not_this_prosally_thread(there, "prosally_agent", TURN))
		self.assertTrue(agui._not_this_prosally_thread(lumina, "prosally_agent", TURN))
		self.assertFalse(agui._not_this_prosally_thread(there, "logix_agent", TURN))
		frappe.set_user(OTHER)
		self.assertTrue(agui._not_this_prosally_thread(mine, "prosally_agent", TURN))

	def test_a_thread_not_tied_to_a_diagram_takes_the_diagram_of_its_next_turn(self):
		frappe.set_user(OWNER)
		name = create_conversation(MODE, "Started without a diagram", OWNER, commit=False)
		self.threads.append(name)
		self.assertFalse(agui._not_this_prosally_thread(name, "prosally_agent", TURN))

		agui._link_to_diagram(name, "prosally_agent", TURN)
		agui._link_to_diagram(
			name, "prosally_agent", {"process_name": PROCESS, "diagram_name": OTHER_DIAGRAM}
		)

		self.assertEqual(
			frappe.db.get_value("Chat Conversation", name, ["process_name", "diagram_name"]),
			(PROCESS, DIAGRAM),
		)
