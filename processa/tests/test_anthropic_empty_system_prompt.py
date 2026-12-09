"""An agent with no system prompt sends no system block: Anthropic rejects an empty text block that carries cache_control."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from processa.processa_engine.agent_runtime import llm_anthropic


class FakeStream:
	async def __aenter__(self):
		return self

	async def __aexit__(self, *exc):
		return False

	async def get_final_message(self):
		return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="OK")])


def request_for(system):
	"""The keyword arguments the adapter sent to the Anthropic client for this system prompt."""
	adapter = llm_anthropic.AnthropicAdapter.__new__(llm_anthropic.AnthropicAdapter)
	adapter._client = MagicMock()
	adapter._client.messages.stream.return_value = FakeStream()
	adapter._model, adapter.effort, adapter.stage, adapter.thinking_min_tokens = "claude-test", "", "", 0
	with patch.object(llm_anthropic, "_forward_text", AsyncMock()), patch.object(llm_anthropic, "_usage_tokens", return_value=(1, 1, 0, 0)):
		result = asyncio.run(adapter.step(system, [{"role": "user", "content": "Say OK."}]))
	assert result.content == "OK"
	return adapter._client.messages.stream.call_args.kwargs


class TestEmptySystemPrompt(unittest.TestCase):
	def test_an_empty_or_blank_system_prompt_sends_no_system_block(self):
		for system in ("", "   \n", None):
			self.assertNotIn("system", request_for(system))

	def test_a_system_prompt_is_sent_as_one_cached_block(self):
		sent = request_for("You are terse.")
		self.assertEqual(sent["system"], [{"type": "text", "text": "You are terse.", "cache_control": {"type": "ephemeral"}}])
