from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.dispatch import google_chat
from processa.utils import google_chat_stream as stream

SPACE = "spaces/STREAMTEST"
MESSAGE = SPACE + "/messages/BBBB"
STREAM = SPACE + "/streamMessages/CCCC"


def api_reply(body):
	reply = MagicMock()
	reply.json.return_value = body
	return reply


class TestGoogleChatStream(FrappeTestCase):
	def tearDown(self):
		frappe.cache.delete_value(stream.stream_key(SPACE))

	def test_start_posts_the_reply_target_and_keeps_the_stream(self):
		reply = api_reply({"name": STREAM, "nextChunkToken": "T1"})
		with patch.object(stream.requests, "post", return_value=reply) as post:
			self.assertTrue(stream.start_stream(MESSAGE, SPACE, "Working on it...", {}))
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/streamMessages"))
		self.assertEqual(
			post.call_args.kwargs["json"], {"referencedMessage": MESSAGE, "progressText": "Working on it..."}
		)
		self.assertEqual(frappe.cache.get_value(stream.stream_key(SPACE)), {"name": STREAM, "token": "T1"})

	def test_start_returns_false_when_google_refuses(self):
		with (
			patch.object(stream.requests, "post", side_effect=requests.HTTPError("403")),
			patch.object(stream.frappe, "log_error") as log_error,
		):
			self.assertFalse(stream.start_stream(MESSAGE, SPACE, "Working on it...", {}))
		log_error.assert_called_once()
		self.assertIsNone(frappe.cache.get_value(stream.stream_key(SPACE)))

	def test_commit_sends_the_answer_with_the_saved_token_and_clears_it(self):
		frappe.cache.set_value(stream.stream_key(SPACE), {"name": STREAM, "token": "T1"})
		with patch.object(stream.requests, "post", return_value=api_reply({})) as post:
			self.assertTrue(stream.commit_stream(SPACE, "Done.", {}))
		self.assertTrue(post.call_args.args[0].endswith(STREAM + ":commit"))
		self.assertEqual(
			post.call_args.kwargs["json"], {"chunkToken": "T1", "streamContentChunks": [{"text": "Done."}]}
		)
		self.assertIsNone(frappe.cache.get_value(stream.stream_key(SPACE)))

	def test_commit_without_a_waiting_stream_sends_nothing(self):
		with patch.object(stream.requests, "post") as post:
			self.assertFalse(stream.commit_stream(SPACE, "Done.", {}))
		post.assert_not_called()

	def test_commit_returns_false_when_google_refuses(self):
		frappe.cache.set_value(stream.stream_key(SPACE), {"name": STREAM, "token": "T1"})
		with (
			patch.object(stream.requests, "post", side_effect=requests.HTTPError("400")),
			patch.object(stream.frappe, "log_error") as log_error,
		):
			self.assertFalse(stream.commit_stream(SPACE, "Done.", {}))
		log_error.assert_called_once()


class TestGoogleChatStreamStep(FrappeTestCase):
	CONFIG = {
		"gchatType": "space",
		"gchatSpaceId": "{{ space }}",
		"gchatStreamStart": "{{ google_message }}",
		"gchatMessage": "Working on it...",
	}

	def run_step(self, started):
		task = SimpleNamespace(data={"space": SPACE, "google_message": MESSAGE})
		instance = SimpleNamespace(context_doctype=None, context_docname=None)
		settings = MagicMock()
		settings.get_password.return_value = "{}"
		with (
			patch.object(google_chat.frappe, "get_cached_doc", return_value=settings),
			patch("google.oauth2.service_account.Credentials.from_service_account_info"),
			patch("google.auth.transport.requests.Request"),
			patch.object(google_chat, "start_stream", return_value=started) as start,
			patch.object(google_chat.requests, "post") as post,
		):
			google_chat.dispatch_google_chat(instance, task, self.CONFIG, "show_progress")
		return start, post

	def test_step_starts_a_stream_for_the_users_message_and_sends_nothing_else(self):
		start, post = self.run_step(True)
		self.assertEqual(start.call_args.args[:3], (MESSAGE, SPACE, "Working on it..."))
		post.assert_not_called()

	def test_step_sends_the_progress_text_as_a_message_when_the_stream_is_refused(self):
		_start, post = self.run_step(False)
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/messages"))
		self.assertEqual(post.call_args.kwargs["json"], {"text": "Working on it..."})


class TestGoogleChatSessionReply(FrappeTestCase):
	DM = "spaces/DM1"
	THREAD = "spaces/DM1/threads/T1"

	def send(self, title, thread_flag="1"):
		instance = SimpleNamespace(context_doctype="Chat Conversation", context_docname="CONV")
		config = {
			"gchatType": "individual",
			"gchatRecipientBasis": "User",
			"gchatEmail": "a@example.com",
			"gchatMessage": "Answer",
			"gchatSessionReply": thread_flag,
		}
		settings = MagicMock()
		settings.get_password.return_value = "{}"
		found = MagicMock(status_code=200)
		found.json.return_value = {"name": self.DM}
		with (
			patch.object(google_chat.frappe, "get_cached_doc", return_value=settings),
			patch.object(google_chat.frappe.db, "get_value", return_value=title),
			patch.object(google_chat, "chat_user_id", return_value="U1"),
			patch("google.oauth2.service_account.Credentials.from_service_account_info"),
			patch("google.auth.transport.requests.Request"),
			patch.object(google_chat.requests, "get", return_value=found),
			patch.object(google_chat.requests, "post") as post,
		):
			google_chat.dispatch_google_chat(instance, SimpleNamespace(data={}), config, "send")
		return post.call_args

	def test_answer_is_posted_into_the_session_thread(self):
		call = self.send("Google Chat " + self.THREAD)
		self.assertEqual(call.kwargs["json"]["thread"], {"name": self.THREAD})
		option = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"
		self.assertEqual(call.kwargs["params"], {"messageReplyOption": option})

	def test_answer_has_no_thread_when_the_conversation_is_for_another_space(self):
		call = self.send("Google Chat spaces/OTHER/threads/T9")
		self.assertNotIn("thread", call.kwargs["json"])
		self.assertEqual(call.kwargs["params"], {})

	def test_answer_has_no_thread_when_the_step_does_not_ask_for_it(self):
		call = self.send("Google Chat " + self.THREAD, thread_flag="")
		self.assertNotIn("thread", call.kwargs["json"])


class TestGoogleChatSpaceStreamReply(FrappeTestCase):
	CONFIG = {
		"gchatType": "space",
		"gchatSpaceId": "{{ space }}",
		"gchatMessage": "{{ reply }}",
		"gchatStreamReply": "1",
	}

	def send(self, streamed):
		values = {"{{ space }}": SPACE, "{{ reply }}": "Hello there"}
		settings = MagicMock()
		settings.get_password.return_value = "{}"
		with (
			patch.object(google_chat.frappe, "get_cached_doc", return_value=settings),
			patch.object(google_chat, "template_renderer", return_value=(lambda text: values[text], None)),
			patch.object(google_chat, "commit_stream", return_value=streamed) as commit,
			patch("google.oauth2.service_account.Credentials.from_service_account_info"),
			patch("google.auth.transport.requests.Request"),
			patch.object(google_chat.requests, "post") as post,
		):
			google_chat.dispatch_google_chat(
				SimpleNamespace(), SimpleNamespace(data={}), self.CONFIG, "answer"
			)
		return commit, post

	def test_a_started_stream_is_filled_with_the_rendered_answer(self):
		commit, post = self.send(streamed=True)
		self.assertEqual(commit.call_args.args[:2], (SPACE, "Hello there"))
		post.assert_not_called()

	def test_the_space_is_read_from_the_step_data_by_the_real_renderer(self):
		settings = MagicMock()
		settings.get_password.return_value = "{}"
		instance = SimpleNamespace(context_doctype=None, context_docname=None)
		config = {**self.CONFIG, "gchatStreamReply": ""}
		with (
			patch.object(google_chat.frappe, "get_cached_doc", return_value=settings),
			patch("google.oauth2.service_account.Credentials.from_service_account_info"),
			patch("google.auth.transport.requests.Request"),
			patch.object(google_chat.requests, "post") as post,
		):
			google_chat.dispatch_google_chat(
				instance, SimpleNamespace(data={"space": SPACE, "reply": "Hello there"}), config, "answer"
			)
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/messages"))
		self.assertEqual(post.call_args.kwargs["json"], {"text": "Hello there"})

	def test_the_answer_is_posted_when_there_is_no_stream_to_fill(self):
		_, post = self.send(streamed=False)
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/messages"))
		self.assertEqual(post.call_args.kwargs["json"], {"text": "Hello there"})
