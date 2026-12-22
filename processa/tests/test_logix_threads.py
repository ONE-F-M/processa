# Copyright (c) 2026, one-fm and contributors
"""Logix thread history: each chat is its own thread on a Script Task and only its owner reads it."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import (
	create_conversation,
	load_history,
	save_bot_message,
	save_user_message,
)
from processa.api import agui, logix_threads
from processa.tests.test_prosally_chat import make_user

MODEL = "ZzLogixThreads Model"
TASK = "Activity_zz_one"
OTHER_TASK = "Activity_zz_two"
USER_A = "zz-logix-threads-a@example.com"
USER_B = "zz-logix-threads-b@example.com"


class TestLogixThreads(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		make_user(USER_A)
		make_user(USER_B)
		self.threads = []
		self.addCleanup(self.remove_threads)

	def remove_threads(self):
		frappe.set_user("Administrator")
		for name in self.threads:
			frappe.db.delete("Chat Message", {"conversation": name})
			frappe.db.delete("Chat Participant", {"parent": name})
			frappe.db.delete("Chat Conversation", {"name": name})
		frappe.db.commit()

	def make_thread(self, user, first="hello", task=TASK, model=MODEL):
		frappe.set_user(user)
		name = create_conversation("Logix", first, user, commit=False)
		agui._link_to_script_task(name, "logix_agent", {"process_model": model, "script_task_id": task})
		save_user_message(name, first)
		self.threads.append(name)
		return name

	def list_as(self, user, task=TASK):
		frappe.set_user(user)
		return logix_threads.list_threads(MODEL, task)

	def test_a_new_logix_chat_is_linked_to_its_user_task_and_model(self):
		name = self.make_thread(USER_A)
		row = frappe.db.get_value(
			"Chat Conversation", name, ["owner", "process_model", "script_task_id"], as_dict=True
		)
		self.assertEqual((row.owner, row.process_model, row.script_task_id), (USER_A, MODEL, TASK))

	def test_a_turn_that_names_no_script_task_or_another_agent_is_not_linked(self):
		frappe.set_user(USER_A)
		plain = create_conversation("Logix", "plain", USER_A, commit=False)
		other = create_conversation("Docu", "docu", USER_A, commit=False)
		agui._link_to_script_task(plain, "logix_agent", {"process_model": MODEL})
		agui._link_to_script_task(other, "docu_agent", {"process_model": MODEL, "script_task_id": TASK})
		for name in (plain, other):
			self.assertEqual(
				frappe.db.get_value("Chat Conversation", name, ["process_model", "script_task_id"]),
				(None, None),
			)

	def test_the_process_model_may_come_from_the_process_context(self):
		scope = logix_threads.thread_scope(
			{"process_context": {"process_model": MODEL}, "script_task_id": TASK}
		)
		self.assertEqual(scope, {"process_model": MODEL, "script_task_id": TASK})

	def test_the_script_task_may_come_from_the_process_contexts_element_id(self):
		scope = logix_threads.thread_scope({"process_context": {"process_model": MODEL, "element_id": TASK}})
		self.assertEqual(scope, {"process_model": MODEL, "script_task_id": TASK})

	def test_a_malformed_or_oversized_scope_is_not_linked(self):
		for context in (
			[],
			"text",
			{"process_context": "text", "script_task_id": TASK},
			{"process_model": MODEL, "script_task_id": {"id": TASK}},
			{"process_model": "  ", "script_task_id": TASK},
			{"process_model": MODEL, "script_task_id": "x" * 141},
		):
			self.assertEqual(logix_threads.thread_scope(context), {}, context)

	def test_a_message_on_another_script_task_starts_a_new_thread(self):
		name = self.make_thread(USER_A)
		same = {"process_model": MODEL, "script_task_id": TASK}
		self.assertFalse(agui._on_another_script_task(name, "logix_agent", same))
		self.assertTrue(
			agui._on_another_script_task(name, "logix_agent", {**same, "script_task_id": OTHER_TASK})
		)
		self.assertFalse(
			agui._on_another_script_task(name, "docu_agent", {**same, "script_task_id": OTHER_TASK})
		)
		self.assertFalse(agui._on_another_script_task(name, "logix_agent", {}))

	def test_the_list_is_latest_activity_first_with_start_last_activity_and_first_message(self):
		older = self.make_thread(USER_A, first="older question")
		newer = self.make_thread(USER_A, first="newer question")
		frappe.db.set_value("Chat Conversation", older, "last_updated", "2030-01-02 00:00:00")
		frappe.db.set_value("Chat Conversation", newer, "last_updated", "2030-01-01 00:00:00")
		rows = self.list_as(USER_A)
		self.assertEqual([row["name"] for row in rows], [older, newer])
		self.assertEqual(rows[0]["last_activity"], "2030-01-02 00:00:00")
		self.assertTrue(rows[0]["started"])
		self.assertEqual(rows[0]["title"], "older question")

	def test_an_untitled_thread_is_labelled_by_its_first_message(self):
		titled = self.make_thread(USER_A, first="titled question")
		untitled = self.make_thread(USER_A, first="opening question")
		frappe.db.set_value("Chat Conversation", untitled, "title", "New chat")
		rows = {row["name"]: row for row in self.list_as(USER_A)}
		self.assertEqual(rows[untitled]["first_message"], "opening question")
		self.assertEqual(rows[titled]["first_message"], "")

	def test_the_list_pages_and_caps_its_page_length(self):
		names = [self.make_thread(USER_A, first=f"question {i}") for i in range(3)]
		frappe.set_user(USER_A)
		first = logix_threads.list_threads(MODEL, TASK, start=0, page_length=2)
		rest = logix_threads.list_threads(MODEL, TASK, start=2, page_length=2)
		self.assertEqual(len(first), 2)
		self.assertEqual(sorted(row["name"] for row in first + rest), sorted(names))
		self.assertEqual(len(logix_threads.list_threads(MODEL, TASK, page_length=10_000)), 3)

	def test_a_user_sees_only_their_own_threads_on_the_script_task(self):
		mine = self.make_thread(USER_A)
		theirs = self.make_thread(USER_B)
		self.assertEqual([row["name"] for row in self.list_as(USER_A)], [mine])
		self.assertEqual([row["name"] for row in self.list_as(USER_B)], [theirs])

	def test_two_script_tasks_in_one_model_keep_separate_history(self):
		first = self.make_thread(USER_A, task=TASK)
		second = self.make_thread(USER_A, task=OTHER_TASK)
		self.assertEqual([row["name"] for row in self.list_as(USER_A, TASK)], [first])
		self.assertEqual([row["name"] for row in self.list_as(USER_A, OTHER_TASK)], [second])

	def test_the_same_task_id_in_another_process_model_is_not_listed(self):
		self.make_thread(USER_A, model="ZzLogixThreads Other Model")
		self.assertEqual(self.list_as(USER_A), [])

	def test_no_threads_gives_an_empty_list(self):
		self.assertEqual(self.list_as(USER_A), [])
		self.assertEqual(logix_threads.list_threads("", ""), [])

	def test_a_reopened_thread_shows_its_messages_in_date_order_with_timestamps(self):
		name = self.make_thread(USER_A, first="first")
		reply = save_bot_message(name, "second")
		last = save_user_message(name, "third")
		first = frappe.db.get_value("Chat Message", {"conversation": name, "text": "first"}, "name")
		frappe.db.set_value("Chat Message", last, "creation", "2020-01-01 10:00:00")
		frappe.db.set_value("Chat Message", reply, "creation", "2020-01-01 11:00:00")
		frappe.db.set_value("Chat Message", first, "creation", "2020-01-01 12:00:00")
		frappe.set_user(USER_A)
		messages = agui.conversation_history(name)
		self.assertEqual([m["content"] for m in messages], ["third", "second", "first"])
		self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user"])
		self.assertEqual(str(messages[0]["timestamp"]), "2020-01-01 10:00:00")

	def test_another_users_thread_reads_as_empty(self):
		name = self.make_thread(USER_A)
		frappe.set_user(USER_B)
		self.assertEqual(agui.conversation_history(name), [])
		self.assertEqual(logix_threads.list_threads(MODEL, TASK), [])

	def test_guests_are_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			logix_threads.list_threads(MODEL, TASK)

	def test_context_holds_only_the_current_threads_messages(self):
		current = self.make_thread(USER_A, first="current thread question")
		save_bot_message(current, "current thread answer")
		self.make_thread(USER_A, first="same task other thread")
		self.make_thread(USER_A, first="other task thread", task=OTHER_TASK)
		self.make_thread(USER_B, first="other user thread")
		frappe.set_user(USER_A)
		texts = [m["content"] for m in load_history(current, limit=30)]
		self.assertEqual(texts, ["current thread question", "current thread answer"])

	def test_history_is_still_there_in_a_later_session(self):
		name = self.make_thread(USER_A)
		frappe.db.rollback()
		frappe.set_user("Guest")
		frappe.set_user(USER_A)
		self.assertEqual([row["name"] for row in logix_threads.list_threads(MODEL, TASK)], [name])
		self.assertEqual(agui.conversation_history(name)[0]["content"], "hello")
