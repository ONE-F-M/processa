# Copyright (c) 2026, one-fm and contributors
"""The Sessions listing shows delegated runs under their ProsAlly conversation."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import create_conversation
from processa.api.sessions import list_conversations

PARENT_MODE = "ZzSessionsProsAlly"
CHILD_MODE = "ZzSessionsLogix"


def make_chat(mode, **link):
	name = create_conversation(mode, f"{mode} chat", "Administrator", commit=False)
	if link:
		frappe.db.set_value("Chat Conversation", name, link)
	return name


class TestSessionsDelegated(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.parent = make_chat(PARENT_MODE)
		self.run_one = make_chat(
			CHILD_MODE, parent_conversation=self.parent, step_element_id="T1", step_element_name="Add up"
		)
		self.run_two = make_chat(
			CHILD_MODE, parent_conversation=self.parent, step_element_id="T2", step_element_name="Check"
		)
		self.direct = make_chat(CHILD_MODE)

	def rows(self, **filters):
		return {r["name"]: r for r in list_conversations(page_length=200, **filters)["conversations"]}

	def test_delegated_runs_sit_under_their_parent_and_have_no_row_of_their_own(self):
		rows = self.rows(search="Chat")
		self.assertIn(self.parent, rows)
		self.assertNotIn(self.run_one, rows)
		self.assertEqual(
			{d["name"] for d in rows[self.parent]["delegated"]}, {self.run_one, self.run_two}
		)
		step = next(d for d in rows[self.parent]["delegated"] if d["name"] == self.run_one)
		self.assertEqual((step["agent"], step["step"]), (CHILD_MODE, "Add up"))

	def test_a_direct_chat_shows_as_before_with_nothing_delegated(self):
		row = self.rows(search="Chat")[self.direct]
		self.assertEqual(row["delegated"], [])

	def test_the_agent_filter_keeps_direct_chats_and_nests_runs_under_their_parent(self):
		rows = self.rows(agent=CHILD_MODE)
		self.assertIn(self.direct, rows)
		self.assertIn(self.parent, rows)
		self.assertNotIn(self.run_one, rows)
		self.assertEqual(len(rows[self.parent]["delegated"]), 2)

	def test_the_total_counts_top_level_rows_only(self):
		total = list_conversations(agent=CHILD_MODE, page_length=200)["total"]
		self.assertEqual(total, len(self.rows(agent=CHILD_MODE)))

	def test_a_run_whose_parent_was_deleted_is_listed_as_its_own_row(self):
		frappe.db.delete("Chat Conversation", {"name": self.parent})
		rows = self.rows(search="Chat")
		self.assertIn(self.run_one, rows)
		self.assertEqual(rows[self.run_one]["delegated"], [])

	def test_active_and_idle_filters_follow_the_newest_message_of_a_chat_or_its_run(self):
		self.assertIn(self.parent, self.rows(status="Idle", search="Chat"))
		self.assertNotIn(self.parent, self.rows(status="Active", search="Chat"))

		frappe.get_doc(
			{"doctype": "Chat Message", "conversation": self.run_one, "role": "user", "content": "hi"}
		).insert(ignore_permissions=True)

		self.assertIn(self.parent, self.rows(status="Active", search="Chat"))
		self.assertNotIn(self.direct, self.rows(status="Active", search="Chat"))
		self.assertIn(self.direct, self.rows(status="Idle", search="Chat"))
