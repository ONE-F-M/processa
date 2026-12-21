# Copyright (c) 2026, one-fm and contributors
"""ProsAlly chat threads: listing, reading and writing a user's threads on one diagram."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import (
	create_conversation,
	save_bot_message,
	save_user_message,
)
from processa.ai_agent_conversations.turn_context import load_history
from processa.api.prosally_chat import (
	append_messages,
	create_thread,
	list_threads,
	thread_messages,
)
from processa.tests.test_prosally_chat import USER_A, USER_B, make_user

PROCESS = "ZzThreads Process"
DIAGRAM = "ZzThreads Diagram"
OTHER_DIAGRAM = "ZzThreads Other Diagram"


def make_thread(user, diagram=DIAGRAM, title="ZzThreads chat"):
	frappe.set_user(user)
	name = create_conversation("ProsAlly", title, user, commit=False)
	frappe.db.set_value("Chat Conversation", name, {"process_name": PROCESS, "diagram_name": diagram})
	frappe.set_user("Administrator")
	return name


class TestProsAllyThreads(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.addCleanup(self.remove_threads)
		make_user(USER_A)
		make_user(USER_B)
		self.older = make_thread(USER_A, title="")
		self.newer = make_thread(USER_A, title="Newer title")
		self.other_user = make_thread(USER_B)
		self.other_diagram = make_thread(USER_A, diagram=OTHER_DIAGRAM)

	def remove_threads(self):
		names = frappe.get_all("Chat Conversation", filters={"process_name": PROCESS}, pluck="name")
		frappe.db.delete("Chat Message", {"conversation": ["in", names]})
		frappe.db.delete("Chat Conversation", {"name": ["in", names]})
		frappe.db.commit()

	def as_user(self, user):
		frappe.set_user(user)

	def test_threads_are_listed_latest_first_with_dates_and_a_title(self):
		frappe.db.set_value(
			"Chat Conversation",
			self.older,
			{"title": "", "creation": "2020-01-01 10:00:00", "last_updated": "2020-01-02 10:00:00"},
		)
		self.as_user(USER_A)
		save_user_message(self.older, "How do I add an approval step?")
		frappe.db.set_value("Chat Conversation", self.older, "last_updated", "2020-01-02 10:00:00")
		result = list_threads(PROCESS, DIAGRAM)
		self.assertEqual([t["name"] for t in result["threads"]], [self.newer, self.older])
		self.assertEqual(result["total"], 2)
		oldest = result["threads"][1]
		self.assertEqual(oldest["started"], "2020-01-01 10:00:00")
		self.assertEqual(oldest["last_activity"], "2020-01-02 10:00:00")
		self.assertEqual(oldest["first_message"], "How do I add an approval step?")
		self.assertEqual(oldest["title"], "How do I add an approval step?")
		self.assertEqual(result["threads"][0]["title"], "Newer title")

	def test_a_user_sees_only_their_own_threads_on_the_diagram(self):
		self.as_user(USER_B)
		self.assertEqual([t["name"] for t in list_threads(PROCESS, DIAGRAM)["threads"]], [self.other_user])

	def test_threads_of_another_diagram_are_not_listed(self):
		self.as_user(USER_A)
		names = [t["name"] for t in list_threads(PROCESS, DIAGRAM)["threads"]]
		self.assertNotIn(self.other_diagram, names)
		self.assertEqual(
			[t["name"] for t in list_threads(PROCESS, OTHER_DIAGRAM)["threads"]], [self.other_diagram]
		)

	def test_a_diagram_with_no_threads_lists_nothing(self):
		self.as_user(USER_A)
		self.assertEqual(list_threads(PROCESS, "ZzThreads Missing"), {"threads": [], "total": 0})
		self.assertEqual(list_threads("", ""), {"threads": [], "total": 0})

	def test_a_thread_opens_with_its_messages_in_date_order_and_timestamps(self):
		self.as_user(USER_A)
		first = save_user_message(self.newer, "question")
		second = save_bot_message(self.newer, "answer")
		frappe.db.set_value("Chat Message", first, "creation", "2021-01-01 02:00:00")
		frappe.db.set_value("Chat Message", second, "creation", "2021-01-01 01:00:00")
		messages = thread_messages(self.newer, PROCESS, DIAGRAM)["messages"]
		self.assertEqual([m["content"] for m in messages], ["answer", "question"])
		self.assertEqual([m["role"] for m in messages], ["assistant", "user"])
		self.assertEqual(messages[0]["timestamp"], "2021-01-01 01:00:00")

	def test_another_users_thread_cannot_be_read_or_written(self):
		self.as_user(USER_B)
		with self.assertRaises(frappe.PermissionError):
			thread_messages(self.newer, PROCESS, DIAGRAM)
		with self.assertRaises(frappe.PermissionError):
			append_messages(self.newer, PROCESS, DIAGRAM, json.dumps([{"role": "user", "content": "hi"}]))

	def test_a_thread_cannot_be_reached_through_another_diagram(self):
		self.as_user(USER_A)
		with self.assertRaises(frappe.PermissionError):
			thread_messages(self.other_diagram, PROCESS, DIAGRAM)
		with self.assertRaises(frappe.PermissionError):
			append_messages(self.other_diagram, PROCESS, DIAGRAM, json.dumps([{"role": "user", "content": "hi"}]))

	def test_a_new_thread_is_linked_to_the_user_and_the_diagram(self):
		self.as_user(USER_A)
		with patch(
			"processa.api.prosally_chat.create_agent_conversation",
			side_effect=lambda agent_id, title, user, commit: create_conversation("ProsAlly", title, user, commit=commit),
		):
			thread = create_thread(PROCESS, DIAGRAM, "Fresh start")["thread"]
		row = frappe.db.get_value(
			"Chat Conversation", thread, ["owner", "process_name", "diagram_name", "title"], as_dict=True
		)
		self.assertEqual(
			(row.owner, row.process_name, row.diagram_name, row.title), (USER_A, PROCESS, DIAGRAM, "Fresh start")
		)
		self.assertIn(thread, [t["name"] for t in list_threads(PROCESS, DIAGRAM)["threads"]])
		with self.assertRaises(frappe.ValidationError):
			create_thread("", DIAGRAM)

	def test_appended_messages_are_kept_in_order_with_timestamps(self):
		self.as_user(USER_A)
		entries = [{"role": "user", "content": "one"}, {"role": "assistant", "content": "two"}]
		saved = append_messages(self.newer, PROCESS, DIAGRAM, json.dumps(entries))["messages"]
		self.assertEqual(len(saved), 2)
		messages = thread_messages(self.newer, PROCESS, DIAGRAM)["messages"]
		self.assertEqual([m["content"] for m in messages], ["one", "two"])
		self.assertTrue(all(m["timestamp"] for m in messages))

	def test_messages_with_an_unknown_role_are_refused_and_nothing_is_saved(self):
		self.as_user(USER_A)
		entries = [{"role": "user", "content": "kept?"}, {"role": "system", "content": "no"}]
		with self.assertRaises(frappe.ValidationError):
			append_messages(self.newer, PROCESS, DIAGRAM, json.dumps(entries))
		self.assertEqual(thread_messages(self.newer, PROCESS, DIAGRAM)["messages"], [])

	def test_the_agent_context_holds_only_the_thread_being_continued(self):
		self.as_user(USER_A)
		save_user_message(self.older, "older thread secret")
		save_user_message(self.newer, "newer thread note")
		text = " ".join(m["content"] for m in load_history(self.newer, limit=20))
		self.assertIn("newer thread note", text)
		self.assertNotIn("older thread secret", text)
