from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.utils import google_chat_reply as reply

SPACE = "spaces/REPLYTEST"
THREAD = SPACE + "/threads/TTTT"
TITLE = "Google Chat " + THREAD


def bot_message(**fields):
	return SimpleNamespace(
		**{"message_type": "Bot", "text": "Done.", "tool_calls": None, "conversation": "CONV", **fields}
	)


class TestGoogleChatReplyQueue(FrappeTestCase):
	def queue(self, doc, title=TITLE, agent_is_chat=True):
		conversation = frappe._dict(title=title, agent_mode="Docu")
		with (
			patch.object(reply.frappe.db, "get_value", return_value=conversation),
			patch.object(reply.frappe.db, "exists", return_value=agent_is_chat),
			patch.object(reply.frappe, "enqueue") as enqueue,
		):
			reply.reply_to_google_chat(doc)
		return enqueue

	def test_a_chat_agent_answer_in_a_google_chat_conversation_is_queued(self):
		enqueue = self.queue(bot_message())
		self.assertEqual(enqueue.call_args.args[0], "processa.utils.google_chat_reply.send_reply")
		self.assertEqual(enqueue.call_args.kwargs["title"], TITLE)
		self.assertEqual(enqueue.call_args.kwargs["text"], "Done.")

	def test_other_messages_and_conversations_are_not_queued(self):
		cases = {
			"user message": (bot_message(message_type="User"), TITLE, True),
			"empty text": (bot_message(text=""), TITLE, True),
			"tool step": (bot_message(tool_calls="[{}]"), TITLE, True),
			"web conversation": (bot_message(), "Docu chat", True),
			"not a chat agent": (bot_message(), TITLE, False),
		}
		for label, (doc, title, agent_is_chat) in cases.items():
			with self.subTest(label):
				self.queue(doc, title, agent_is_chat).assert_not_called()


class TestGoogleChatSendReply(FrappeTestCase):
	def send(self, title, text="Done.", streamed=False):
		with (
			patch.object(reply, "chat_headers", return_value={}),
			patch.object(reply, "commit_stream", return_value=streamed) as commit,
			patch.object(reply.requests, "post", return_value=MagicMock()) as post,
		):
			reply.send_reply(title, text)
		return post, commit

	def test_the_answer_is_posted_into_the_session_thread(self):
		post, _ = self.send(TITLE)
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/messages"))
		self.assertEqual(post.call_args.kwargs["json"], {"text": "Done.", "thread": {"name": THREAD}})
		self.assertEqual(
			post.call_args.kwargs["params"], {"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}
		)

	def test_without_a_session_there_is_no_thread(self):
		post, _ = self.send("Google Chat " + SPACE)
		self.assertEqual(post.call_args.kwargs["json"], {"text": "Done."})

	def test_a_waiting_progress_reply_is_filled_instead_of_posting(self):
		post, commit = self.send(TITLE, streamed=True)
		commit.assert_called_once()
		post.assert_not_called()

	def test_a_long_answer_is_cut_to_the_message_limit(self):
		post, _ = self.send(TITLE, text="x" * 5000)
		self.assertEqual(len(post.call_args.kwargs["json"]["text"]), reply.MAX_TEXT)


class TestGoogleChatConversationReply(FrappeTestCase):
	def dispatch(self, title, flag="1"):
		from processa.processa_engine.dispatch import google_chat

		instance = SimpleNamespace(context_doctype="Chat Conversation", context_docname="CONV")
		config = {
			"gchatType": "individual",
			"gchatRecipientBasis": "User",
			"gchatEmail": "a@example.com",
			"gchatMessage": "Answer",
			"gchatReplyInConversation": flag,
		}
		with (
			patch.object(google_chat.frappe.db, "get_value", return_value=title),
			patch.object(reply, "send_reply") as send,
			patch.object(google_chat.frappe, "get_cached_doc", side_effect=AssertionError("DM path used")),
		):
			google_chat.dispatch_google_chat(instance, SimpleNamespace(data={}), config, "send")
		return send

	def test_the_answer_goes_to_the_space_and_thread_of_the_conversation(self):
		send = self.dispatch(TITLE)
		send.assert_called_once_with(TITLE, "Answer")

	def test_a_conversation_outside_google_chat_keeps_the_direct_message_path(self):
		with self.assertRaises(AssertionError):
			self.dispatch("Docu chat")
