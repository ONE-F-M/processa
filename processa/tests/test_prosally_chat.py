# Copyright (c) 2026, one-fm and contributors
"""Reopening the ProsAlly chat on a diagram: who resumes what, saved card states and delegated work."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import (
	create_conversation,
	save_bot_message,
	save_user_message,
)
from processa.api import agui
from processa.api.prosally_chat import resume_conversation, running_delegations, set_card_state
from processa.api.server_scripts import end_chat_conversation

PROCESS = "ZzReopen Process"
DIAGRAM = "ZzReopen Diagram"
USER_A = "zz-reopen-a@example.com"
USER_B = "zz-reopen-b@example.com"
CHOICE = {"agent_result": {"intent": "CONFIRM", "response": "Apply this?", "options": ["Yes", "No"]}}


def make_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Zz", "send_welcome_email": 0}
		).insert(ignore_permissions=True)  # test fixture
	return email


def make_chat(user, diagram=DIAGRAM, process=PROCESS):
	frappe.set_user(user)
	name = create_conversation("ProsAlly", "ZzReopen chat", user, commit=False)
	frappe.db.set_value("Chat Conversation", name, {"process_name": process, "diagram_name": diagram})
	frappe.set_user("Administrator")
	return name


def make_task(parent, state="working", **fields):
	doc = frappe.get_doc(
		{
			"doctype": "A2A Task",
			"task_id": frappe.generate_hash(length=12),
			"direction": "Internal",
			"state": state,
			"parent_conversation": parent,
			**fields,
		}
	)
	with patch("processa.processa_engine.triggers._maybe_start_instance", return_value=None):
		doc.insert(ignore_permissions=True)  # test fixture
	return doc


class TestReopenProsAlly(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		make_user(USER_A)
		make_user(USER_B)
		self.older = make_chat(USER_A)
		self.newer = make_chat(USER_A)
		self.other_user = make_chat(USER_B)
		self.other_diagram = make_chat(USER_A, diagram="ZzReopen Other")

	def resume(self, user, diagram=DIAGRAM):
		frappe.set_user(user)
		return resume_conversation(PROCESS, diagram)["conversation"]

	def test_a_user_resumes_their_newest_conversation_on_the_diagram(self):
		frappe.db.set_value("Chat Conversation", self.older, "creation", "2020-01-01 00:00:00")
		self.assertEqual(self.resume(USER_A), self.newer)

	def test_another_user_on_the_same_diagram_gets_their_own_conversation(self):
		self.assertEqual(self.resume(USER_B), self.other_user)
		self.assertNotIn(self.resume(USER_B), (self.older, self.newer))

	def test_a_user_with_no_conversation_on_the_diagram_resumes_nothing(self):
		make_user("zz-reopen-c@example.com")
		self.assertEqual(self.resume("zz-reopen-c@example.com"), "")
		self.assertEqual(self.resume(USER_A, diagram="ZzReopen Missing"), "")

	def test_a_new_prosally_conversation_is_linked_to_its_diagram(self):
		fresh = create_conversation("ProsAlly", "ZzReopen new", USER_A, commit=False)
		agui._link_to_diagram(fresh, "prosally_agent", {"process_name": PROCESS, "diagram_name": DIAGRAM})
		self.assertEqual(frappe.db.get_value("Chat Conversation", fresh, ["process_name", "diagram_name"]), (PROCESS, DIAGRAM))
		other = create_conversation("Logix", "ZzReopen other", USER_A, commit=False)
		agui._link_to_diagram(other, "logix_agent", {"process_name": PROCESS, "diagram_name": DIAGRAM})
		self.assertEqual(frappe.db.get_value("Chat Conversation", other, ["process_name", "diagram_name"]), (None, None))

	def test_a_closed_thread_is_continued_and_any_other_conversation_starts_a_new_one(self):
		turn = {"process_name": PROCESS, "diagram_name": DIAGRAM}
		mode = patch("processa.api.prosally_chat.prosally_mode", return_value="ProsAlly")
		mode.start()
		self.addCleanup(mode.stop)
		frappe.set_user(USER_A)
		frappe.db.set_value("Chat Conversation", self.newer, "status", "Closed")
		self.assertFalse(agui._not_this_prosally_thread(self.newer, "prosally_agent", turn))
		self.assertTrue(agui._not_this_prosally_thread(self.other_diagram, "prosally_agent", turn))
		self.assertTrue(agui._not_this_prosally_thread(self.other_user, "prosally_agent", turn))
		self.assertTrue(agui._not_this_prosally_thread("no-such-conversation", "prosally_agent", turn))
		self.assertFalse(agui._not_this_prosally_thread(self.other_user, "logix_agent", turn))

	def test_a_thread_shows_only_its_own_messages(self):
		frappe.set_user(USER_A)
		save_user_message(self.older, "first question")
		save_user_message(self.newer, "second question")
		self.addCleanup(self.remove_messages, self.older, self.newer)
		self.assertEqual([m["content"] for m in agui.conversation_history(self.newer)], ["second question"])
		self.assertEqual([m["content"] for m in agui.conversation_history(self.older)], ["first question"])

	def test_another_users_history_is_empty(self):
		frappe.set_user(USER_A)
		save_user_message(self.newer, "private")
		self.addCleanup(self.remove_messages, self.newer)
		frappe.set_user(USER_B)
		self.assertEqual(agui.conversation_history(self.newer), [])

	def remove_messages(self, *conversations):
		for conversation in conversations:
			frappe.db.delete("Chat Message", {"conversation": conversation})
		frappe.db.commit()


class TestCardStates(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		make_user(USER_A)
		make_user(USER_B)
		self.chat = make_chat(USER_A)
		frappe.set_user(USER_A)
		save_user_message(self.chat, "go")
		self.reply = save_bot_message(self.chat, "Apply this?", metadata=CHOICE)
		self.addCleanup(self.remove)

	def remove(self):
		frappe.db.delete("Chat Message", {"conversation": self.chat})
		frappe.db.commit()

	def card(self):
		return agui.conversation_history(self.chat)[-1]["events"][0]

	def test_a_card_has_no_state_until_the_user_acts(self):
		self.assertEqual(self.card()["state"], "")

	def test_the_state_saved_on_a_card_comes_back_with_the_history(self):
		set_card_state(self.reply, "onefm.choice", 0, "apply-diagram")
		self.assertEqual(self.card()["state"], "apply-diagram")
		saved = json.loads(frappe.db.get_value("Chat Message", self.reply, "metadata"))
		self.assertEqual(saved["card_states"], {"onefm.choice#0": "apply-diagram"})
		self.assertIn("agent_result", saved)

	def test_another_user_cannot_save_a_state_on_the_card(self):
		frappe.set_user(USER_B)
		with self.assertRaises(frappe.PermissionError):
			set_card_state(self.reply, "onefm.choice", 0, "apply-diagram")

	def test_an_action_that_is_not_a_card_action_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			set_card_state(self.reply, "onefm.choice", 0, "<script>")


class TestKeepOpenWhileWorking(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		make_user(USER_A)
		self.chat = make_chat(USER_A)

	def test_a_conversation_with_a_queued_or_running_step_is_not_ended(self):
		for state in ("submitted", "working"):
			task = make_task(self.chat, state)
			self.assertTrue(running_delegations(self.chat))
			result = end_chat_conversation(self.chat)
			self.assertEqual(result.get("kept_open"), True)
			self.assertEqual(frappe.db.get_value("Chat Conversation", self.chat, "status"), "Open")
			frappe.delete_doc("A2A Task", task.name, ignore_permissions=True, force=True)  # test fixture

	def test_a_conversation_whose_steps_have_finished_is_ended_as_before(self):
		make_task(self.chat, "completed")
		self.assertFalse(running_delegations(self.chat))
		result = end_chat_conversation(self.chat)
		self.assertNotIn("kept_open", result)
		self.assertEqual(frappe.db.get_value("Chat Conversation", self.chat, "status"), "Closed")


class TestHistoryCarriesWork(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		make_user(USER_A)
		self.chat = make_chat(USER_A)
		frappe.set_user(USER_A)
		save_user_message(self.chat, "go")
		self.addCleanup(self.remove)
		log = [{"kind": "status", "state": "working"}, {"kind": "tool_start", "toolCallId": "c1", "toolCallName": "read"}]
		self.task = make_task(
			self.chat,
			"working",
			event_log=json.dumps(log),
			request_payload=json.dumps({"instruction": "write it", "context": {"element_id": "T1", "element_name": "Add up"}}),
		)

	def remove(self):
		frappe.db.delete("Chat Message", {"conversation": self.chat})
		frappe.db.commit()

	def test_a_delegated_step_comes_back_with_its_brief_state_and_saved_steps(self):
		work = [e for e in agui.conversation_history(self.chat) if e["role"] == "work"]
		self.assertEqual(len(work), 1)
		entry = work[0]
		self.assertEqual((entry["task"], entry["state"], entry["brief"]), (self.task.name, "working", "write it"))
		self.assertEqual(entry["step"], {"element_id": "T1", "element_name": "Add up"})
		self.assertEqual([e["kind"] for e in entry["event_log"]], ["status", "tool_start"])

	def test_a_step_names_the_agent_that_ran_it(self):
		config = frappe.db.get_value("AI Agent Configuration", {"enabled": 1}, ["name", "agent_id"], as_dict=True)
		self.task.db_set("agent_configuration", config.name)
		work = [e for e in agui.conversation_history(self.chat) if e["role"] == "work"]
		self.assertEqual(work[0]["agent"], config.agent_id)

	def test_work_sits_after_the_message_that_started_it(self):
		roles = [e["role"] for e in agui.conversation_history(self.chat)]
		self.assertEqual(roles, ["user", "work"])
