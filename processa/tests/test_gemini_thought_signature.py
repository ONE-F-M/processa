# Copyright (c) 2026, one-fm and contributors
"""Gemini's thought_signature on a function call survives the round trip through the transcript."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from google.genai import types

from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.agent_runtime.llm_gemini import GeminiAdapter


def _adapter(response) -> GeminiAdapter:
	adapter = GeminiAdapter(api_key="test-key", model="gemini-2.5-flash")
	adapter._client = MagicMock()
	adapter._client.aio.models.generate_content = AsyncMock(return_value=response)
	return adapter


def _response(*parts) -> types.GenerateContentResponse:
	return types.GenerateContentResponse(
		candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))]
	)


class TestGeminiThoughtSignature(FrappeTestCase):
	def test_a_function_call_keeps_its_signature(self):
		part = types.Part(
			function_call=types.FunctionCall(name="send_greeting", args={}),
			thought_signature=b"sig",
		)
		adapter = _adapter(_response(part))

		result = asyncio.run(adapter.step(system="", transcript=[{"role": "user", "content": "Hi"}]))

		self.assertEqual(result.tool_calls[0].thought_signature, "c2ln")

	def test_the_signature_is_sent_back_with_the_call(self):
		adapter = _adapter(_response(types.Part(text="Hello")))
		transcript = [
			{"role": "user", "content": "Hi"},
			{
				"role": "assistant",
				"content": "",
				"tool_calls": [
					{
						"id": "send_greeting::0",
						"name": "send_greeting",
						"arguments": {},
						"thought_signature": "c2ln",
					}
				],
			},
			{"role": "tool_results", "results": [{"name": "send_greeting", "content": "sent"}]},
		]

		asyncio.run(adapter.step(system="", transcript=transcript))

		contents = adapter._client.aio.models.generate_content.call_args.kwargs["contents"]
		self.assertEqual(contents[1].parts[0].thought_signature, b"sig")

	def test_a_call_without_a_signature_sends_none(self):
		adapter = _adapter(_response(types.Part(text="Hello")))
		transcript = [
			{"role": "user", "content": "Hi"},
			{
				"role": "assistant",
				"content": "",
				"tool_calls": [{"id": "x::0", "name": "x", "arguments": {}}],
			},
			{"role": "tool_results", "results": [{"name": "x", "content": "ok"}]},
		]

		asyncio.run(adapter.step(system="", transcript=transcript))

		contents = adapter._client.aio.models.generate_content.call_args.kwargs["contents"]
		self.assertIsNone(contents[1].parts[0].thought_signature)
