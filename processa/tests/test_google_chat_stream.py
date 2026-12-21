from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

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
		with (
			patch.object(stream, "chat_headers", return_value={}),
			patch.object(stream.requests, "post", return_value=reply) as post,
		):
			self.assertTrue(stream.start_stream(MESSAGE, SPACE))
		self.assertTrue(post.call_args.args[0].endswith(SPACE + "/streamMessages"))
		self.assertEqual(post.call_args.kwargs["json"]["referencedMessage"], MESSAGE)
		self.assertEqual(frappe.cache.get_value(stream.stream_key(SPACE)), {"name": STREAM, "token": "T1"})

	def test_start_returns_false_when_google_refuses(self):
		with (
			patch.object(stream, "chat_headers", return_value={}),
			patch.object(stream.requests, "post", side_effect=requests.HTTPError("403")),
			patch.object(stream.frappe, "log_error") as log_error,
		):
			self.assertFalse(stream.start_stream(MESSAGE, SPACE))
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
