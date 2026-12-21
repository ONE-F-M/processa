from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.chat_persistence import create_conversation, save_bot_message
from processa.api import docu_threads
from processa.api.agui import _not_this_docu_thread

OWNER = "docu.threads.owner@example.com"
OTHER = "docu.threads.other@example.com"
FORM_A = "Docu Thread Probe A"
FORM_B = "Docu Thread Probe B"


def _make_user(email: str) -> None:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Docu Probe", "send_welcome_email": 0}
		).insert(ignore_permissions=True)


def _remove_probe_threads() -> None:
	"""Saving a message commits, so the probe threads are deleted rather than rolled back."""
	threads = frappe.get_all("Chat Conversation", filters={"reference_doctype": ["like", "Docu Thread Probe%"]}, pluck="name")
	if threads:
		frappe.db.delete("Chat Message", {"conversation": ["in", threads]})
		frappe.db.delete("Chat Conversation", {"name": ["in", threads]})


class TestDocuThreads(FrappeTestCase):
	def setUp(self):
		_make_user(OWNER)
		_make_user(OTHER)
		_remove_probe_threads()
		frappe.set_user(OWNER)

	def tearDown(self):
		frappe.set_user("Administrator")
		_remove_probe_threads()

	def _append(self, doctype, message, thread=None):
		def create(agent_id, title=None, user=None, commit=True):
			return create_conversation("Docu", title, user, commit=False)

		with patch.object(docu_threads, "create_agent_conversation", create):
			return docu_threads.append_message(doctype, message, thread)

	def test_a_conversation_is_saved_as_a_thread_for_the_user_and_doctype(self):
		result = self._append(FORM_A, "Add a status field")

		row = frappe.db.get_value(
			"Chat Conversation", result["thread"], ["owner", "reference_doctype", "title"], as_dict=True
		)
		self.assertEqual(row.owner, OWNER)
		self.assertEqual(row.reference_doctype, FORM_A)
		self.assertEqual(row.title, "Add a status field")
		self.assertEqual(frappe.db.get_value("Chat Message", result["message"], "conversation"), result["thread"])

	def test_appending_adds_to_the_same_thread(self):
		first = self._append(FORM_A, "First question")
		second = self._append(FORM_A, "Second question", first["thread"])

		self.assertEqual(second["thread"], first["thread"])
		messages = docu_threads.get_thread(FORM_A, first["thread"])["messages"]
		self.assertEqual([m["content"] for m in messages], ["First question", "Second question"])

	def test_a_thread_opens_with_every_message_timestamped_in_date_order(self):
		thread = self._append(FORM_A, "Question")["thread"]
		save_bot_message(thread, "Answer")
		self._append(FORM_A, "Follow up", thread)
		frappe.db.set_value("Chat Message", {"conversation": thread, "text": "Question"}, "creation", "2026-01-01 10:00:00")
		frappe.db.set_value("Chat Message", {"conversation": thread, "text": "Answer"}, "creation", "2026-01-01 10:05:00")
		frappe.db.set_value("Chat Message", {"conversation": thread, "text": "Follow up"}, "creation", "2026-01-01 10:10:00")

		messages = docu_threads.get_thread(FORM_A, thread)["messages"]

		self.assertEqual([m["content"] for m in messages], ["Question", "Answer", "Follow up"])
		self.assertTrue(all(m["timestamp"] for m in messages))

	def test_the_list_has_the_latest_thread_first_with_dates_and_title(self):
		older = self._append(FORM_A, "Older thread")["thread"]
		newer = self._append(FORM_A, "Newer thread")["thread"]
		frappe.db.set_value("Chat Conversation", older, "last_updated", "2026-01-01 09:00:00")
		frappe.db.set_value("Chat Conversation", newer, "last_updated", "2026-01-02 09:00:00")

		rows = docu_threads.list_threads(FORM_A)

		self.assertEqual([r.name for r in rows], [newer, older])
		self.assertEqual(rows[0].title, "Newer thread")
		self.assertTrue(rows[0].creation)
		self.assertTrue(rows[0].last_updated)

	def test_activity_in_an_older_thread_moves_it_to_the_top(self):
		older = self._append(FORM_A, "Older thread")["thread"]
		newer = self._append(FORM_A, "Newer thread")["thread"]
		frappe.db.set_value("Chat Conversation", older, "last_updated", "2026-01-01 09:00:00")
		frappe.db.set_value("Chat Conversation", newer, "last_updated", "2026-01-02 09:00:00")

		self._append(FORM_A, "Back again", older)

		self.assertEqual([r.name for r in docu_threads.list_threads(FORM_A)], [older, newer])

	def test_threads_of_one_doctype_never_show_on_another(self):
		on_a = self._append(FORM_A, "About A")["thread"]
		on_b = self._append(FORM_B, "About B")["thread"]

		self.assertEqual([r.name for r in docu_threads.list_threads(FORM_A)], [on_a])
		self.assertEqual([r.name for r in docu_threads.list_threads(FORM_B)], [on_b])
		self.assertEqual(docu_threads.get_thread(FORM_B, on_a)["messages"], [])

	def test_a_user_sees_only_their_own_threads(self):
		mine = self._append(FORM_A, "Mine")["thread"]
		frappe.set_user(OTHER)
		theirs = self._append(FORM_A, "Theirs")["thread"]

		self.assertEqual([r.name for r in docu_threads.list_threads(FORM_A)], [theirs])
		self.assertEqual(docu_threads.get_thread(FORM_A, mine)["messages"], [])
		frappe.set_user(OWNER)
		self.assertEqual([r.name for r in docu_threads.list_threads(FORM_A)], [mine])

	def test_appending_to_another_users_thread_is_refused(self):
		frappe.set_user(OTHER)
		theirs = self._append(FORM_A, "Theirs")["thread"]
		frappe.set_user(OWNER)

		with self.assertRaises(frappe.PermissionError):
			self._append(FORM_A, "Sneaking in", theirs)
		self.assertEqual(frappe.db.count("Chat Message", {"conversation": theirs}), 1)

	def test_appending_to_a_thread_on_another_doctype_is_refused(self):
		on_b = self._append(FORM_B, "About B")["thread"]

		with self.assertRaises(frappe.PermissionError):
			self._append(FORM_A, "Wrong form", on_b)

	def test_a_doctype_with_no_threads_lists_empty(self):
		self.assertEqual(docu_threads.list_threads("Docu Thread Probe Empty"), [])

	def test_a_guest_cannot_use_the_endpoints(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			docu_threads.list_threads(FORM_A)

	def test_a_turn_only_continues_the_users_own_thread_on_that_doctype(self):
		mine = self._append(FORM_A, "Mine")["thread"]
		on_b = self._append(FORM_B, "About B")["thread"]

		self.assertFalse(_not_this_docu_thread(mine, "docu_agent", {"doctype": FORM_A}))
		self.assertTrue(_not_this_docu_thread(on_b, "docu_agent", {"doctype": FORM_A}))
		frappe.set_user(OTHER)
		self.assertTrue(_not_this_docu_thread(mine, "docu_agent", {"doctype": FORM_A}))
		self.assertFalse(_not_this_docu_thread(mine, "logix_agent", {"doctype": FORM_B}))
