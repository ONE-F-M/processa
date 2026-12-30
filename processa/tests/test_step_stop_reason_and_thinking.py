# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Each saved step keeps why the model stopped, what it thought and how many tokens the thinking took."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_observability import observability as obs
from processa.ai_agent_observability.tests import test_run_tree
from processa.processa_engine.agent_runtime.llm_types import StepResult, StepToolCall
from processa.tests import test_agent_callback
from processa.tests.test_ai_step_loop import FakeStepAdapter, _auto_tool, _human_tool, _run

FIELDS = ["stop_reason", "provider_stop_reason", "thinking", "thinking_file", "thinking_tokens"]
THOUGHT = {"type": "thinking", "thinking": "plan the lookup", "signature": "sig"}
REDACTED = {"type": "redacted_thinking", "data": "opaque"}


def _saved(run_name):
	return frappe.get_all(
		"AI Agent Step", filters={"run": run_name}, fields=FIELDS, order_by="step_index asc"
	)


class TestLoopKeepsStopReasonAndThinking(FrappeTestCase):
	def test_the_trace_carries_the_stop_reason_and_the_readable_thinking(self):
		adapter = FakeStepAdapter(
			[
				StepResult(
					content="done", stop_reason="end_turn", thinking=[THOUGHT, REDACTED], thinking_tokens=120
				),
			]
		)
		completion, _suspension = _run(adapter, [_auto_tool()])

		turn = completion.trace[0]
		self.assertEqual(turn.stop_reason, "end_turn")
		self.assertEqual(turn.thinking, "plan the lookup")
		self.assertEqual(turn.thinking_tokens, 120)

	def test_turns_from_before_a_pause_keep_both(self):
		paused = FakeStepAdapter(
			[
				StepResult(
					stop_reason="tool_use",
					thinking=[THOUGHT],
					tool_calls=[StepToolCall(id="toolu_h", name="approval", arguments={})],
				),
			]
		)
		_completion, suspension = _run(paused, [_auto_tool(), _human_tool()])
		resume = {
			"transcript": suspension.transcript,
			"trace": suspension.trace,
			"pending_call": suspension.pending_call,
			"deferred_results": suspension.deferred_results,
			"turns_used": suspension.turns_used,
			"human_result": "approved",
		}
		resumed = FakeStepAdapter([StepResult(content="done", stop_reason="end_turn")])
		completion, _suspension = _run(resumed, [_auto_tool(), _human_tool()], resume=resume)

		self.assertEqual([t.stop_reason for t in completion.trace], ["tool_use", "end_turn"])
		self.assertEqual(completion.trace[0].thinking, "plan the lookup")


class TestStepsSaveStopReasonAndThinking(test_run_tree.RunTreeFixture):
	def _one(self, **turn):
		run = self._run(status="Running")
		obs.record_selector_turns(run, [{"role": "assistant", "content": "x", **turn}])
		return _saved(run.name)[0]

	def test_the_provider_value_is_kept_beside_the_atif_value(self):
		step = self._one(stop_reason="end_turn")
		self.assertEqual((step.stop_reason, step.provider_stop_reason), ("completed", "end_turn"))

	def test_a_turn_that_called_tools_stopped_for_tools(self):
		calls = [{"name": "lookup", "arguments": {}, "result": "a"}]
		step = self._one(role="tool", stop_reason="stop", tool_calls=calls)
		self.assertEqual((step.stop_reason, step.provider_stop_reason), ("tools", "stop"))

	def test_a_cut_off_and_a_gemini_value_are_mapped(self):
		self.assertEqual(self._one(stop_reason="length").stop_reason, "max_tokens")
		step = self._one(stop_reason="SAFETY")
		self.assertEqual((step.stop_reason, step.provider_stop_reason), ("refused", "SAFETY"))

	def test_a_value_with_no_atif_match_is_saved_in_lower_case(self):
		self.assertEqual(self._one(stop_reason="pause_turn").stop_reason, "pause_turn")

	def test_short_thinking_is_saved_inline(self):
		step = self._one(thinking="plan the lookup")
		self.assertEqual(step.thinking, "plan the lookup")
		self.assertFalse(step.thinking_file)

	def test_long_thinking_goes_to_a_file(self):
		text = "p" * (obs._MAX_INLINE_CHARS + 1)
		run = self._run(status="Running")
		self.addCleanup(frappe.db.delete, "AI Agent Step", {"run": run.name})
		obs.record_selector_turns(run, [{"role": "assistant", "content": "x", "thinking": text}])
		step = _saved(run.name)[0]
		self.assertFalse(step.thinking)
		self.assertEqual(frappe.get_doc("File", step.thinking_file).get_content(), text)

	def test_thinking_tokens_are_saved_only_when_reported(self):
		self.assertEqual(self._one(thinking_tokens=120).thinking_tokens, "120")
		self.assertFalse(self._one(thinking_tokens=0).thinking_tokens)
		self.assertFalse(self._one(thinking_tokens=None).thinking_tokens)

	def test_a_turn_with_none_of_them_saves_every_field_empty(self):
		step = self._one()
		self.assertFalse(any(step.get(f) for f in FIELDS))


class TestSandboxStepsSaveTheStopReason(test_agent_callback.CallbackCase):
	def _report(self, turn):
		run = self._run()
		self._post(
			{
				"correlation_id": run.name,
				"status": "tests_passed",
				"pr_url": "https://github.com/o/r/pull/9",
				"agent_model": "claude-haiku-4-5-20251001",
				"agent_trace": [{"role": "assistant", "content": "done", "tool_calls": [], **turn}],
				"agent_usage": {"input_tokens": 10, "output_tokens": 5},
			}
		)
		return _saved(frappe.db.get_value("Agent Sandbox Run", run.name, "ai_agent_run"))[0]

	def test_a_stop_reason_in_the_sandbox_trace_is_saved(self):
		step = self._report({"stop_reason": "end_turn"})
		self.assertEqual((step.stop_reason, step.provider_stop_reason), ("completed", "end_turn"))

	def test_a_sandbox_trace_without_one_saves_the_fields_empty(self):
		self.assertFalse(any(self._report({}).get(f) for f in FIELDS))


class TestAdaptersReportThinkingTokens(FrappeTestCase):
	def test_gemini_counts_thinking_in_the_output_tokens(self):
		from types import SimpleNamespace

		from processa.processa_engine.agent_runtime import llm_gemini

		usage = SimpleNamespace(prompt_token_count=200, candidates_token_count=4, thoughts_token_count=6)
		response = SimpleNamespace(usage_metadata=usage)
		self.assertEqual(llm_gemini._usage_tokens(response), (200, 10, 0, 0))
		self.assertEqual(llm_gemini._thinking_tokens(response), 6)

	def test_openai_reports_reasoning_tokens_and_none_when_there_are_none(self):
		from types import SimpleNamespace

		from processa.processa_engine.agent_runtime import llm_openai

		def response(reasoning):
			details = SimpleNamespace(reasoning_tokens=reasoning)
			return SimpleNamespace(
				usage=SimpleNamespace(completion_tokens=9, completion_tokens_details=details)
			)

		self.assertEqual(llm_openai._thinking_tokens(response(5)), 5)
		self.assertIsNone(llm_openai._thinking_tokens(response(0)))
		self.assertIsNone(llm_openai._thinking_tokens(SimpleNamespace(usage=None)))
