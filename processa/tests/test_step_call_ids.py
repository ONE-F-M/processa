# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Each saved step keeps the provider's response id, and each Tool Call row the id the model gave the call."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_observability import observability as obs
from processa.ai_agent_observability.tests import test_run_tree
from processa.processa_engine.agent_runtime.llm_types import StepResult, StepToolCall
from processa.tests import test_agent_callback
from processa.tests.test_ai_step_loop import FakeStepAdapter, _auto_tool, _human_tool, _run


def _saved(run_name):
	steps = frappe.get_all(
		"AI Agent Step", filters={"run": run_name}, fields=["name", "response_id"], order_by="step_index asc"
	)
	for step in steps:
		step.call_ids = frappe.get_all(
			"AI Agent Tool Call", filters={"parent": step.name}, pluck="tool_call_id", order_by="idx asc"
		)
	return steps


class TestLoopKeepsTheIds(FrappeTestCase):
	def test_the_trace_carries_the_response_id_and_each_call_id(self):
		adapter = FakeStepAdapter(
			[
				StepResult(
					response_id="msg_1",
					tool_calls=[
						StepToolCall(id="toolu_1", name="lookup", arguments={}),
						StepToolCall(id="toolu_2", name="missing", arguments={}),
					],
				),
				StepResult(content="done", response_id="msg_2"),
			]
		)
		completion, _suspension = _run(adapter, [_auto_tool()])

		self.assertEqual([t.response_id for t in completion.trace], ["msg_1", "msg_2"])
		self.assertEqual([c.id for c in completion.trace[0].tool_calls], ["toolu_1", "toolu_2"])

	def test_turns_from_before_a_pause_keep_their_ids(self):
		paused = FakeStepAdapter(
			[
				StepResult(
					response_id="msg_1",
					tool_calls=[
						StepToolCall(id="toolu_1", name="lookup", arguments={}),
						StepToolCall(id="toolu_h", name="approval", arguments={}),
					],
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
		resumed = FakeStepAdapter([StepResult(content="done", response_id="msg_2")])
		completion, _suspension = _run(resumed, [_auto_tool(), _human_tool()], resume=resume)

		self.assertEqual([t.response_id for t in completion.trace], ["msg_1", "msg_2"])
		self.assertEqual(completion.trace[0].tool_calls[0]["id"], "toolu_1")


class TestStepsSaveTheIds(test_run_tree.RunTreeFixture):
	def test_a_turn_saves_its_response_id_and_one_id_per_call(self):
		run = self._run(status="Running")
		obs.record_selector_turns(
			run,
			[
				{
					"role": "tool",
					"response_id": "msg_1",
					"tool_calls": [
						{"id": "toolu_1", "name": "lookup", "arguments": {}, "result": "a"},
						{"id": "toolu_2", "name": "lookup", "arguments": {}, "result": "b"},
					],
				},
				{"role": "assistant", "content": "done", "response_id": "msg_2"},
			],
		)

		steps = _saved(run.name)
		self.assertEqual([s.response_id for s in steps], ["msg_1", "msg_2"])
		self.assertEqual(steps[0].call_ids, ["toolu_1", "toolu_2"])

	def test_a_turn_without_ids_saves_both_fields_empty(self):
		run = self._run(status="Running")
		obs.record_selector_turns(
			run, [{"role": "tool", "tool_calls": [{"name": "lookup", "arguments": {}, "result": "a"}]}]
		)

		step = _saved(run.name)[0]
		self.assertFalse(step.response_id)
		self.assertFalse(step.call_ids[0])

	def test_a_paused_call_keeps_its_id_when_its_answer_is_attached(self):
		run = self._run(status="Running")
		step = obs.record_ai_step(run, 1, "tool", "", response_id="msg_1")

		self.assertTrue(obs.attach_resolved_call(step.name, run, "approval", {}, "approved", "toolu_h"))
		self.assertEqual(_saved(run.name)[0].call_ids, ["toolu_h"])


class TestSandboxStepsSaveTheIds(test_agent_callback.CallbackCase):
	def _report(self, trace):
		run = self._run()
		self._post(
			{
				"correlation_id": run.name,
				"status": "tests_passed",
				"pr_url": "https://github.com/o/r/pull/9",
				"agent_model": "claude-haiku-4-5-20251001",
				"agent_trace": trace,
				"agent_usage": {"input_tokens": 10, "output_tokens": 5},
			}
		)
		return _saved(frappe.db.get_value("Agent Sandbox Run", run.name, "ai_agent_run"))

	def test_ids_in_the_sandbox_trace_are_saved(self):
		steps = self._report(
			[
				{
					"role": "assistant",
					"content": "",
					"response_id": "msg_1",
					"tool_calls": [
						{
							"id": "toolu_1",
							"name": "read_file",
							"arguments": {},
							"result": {},
							"status": "Success",
						}
					],
				},
			]
		)

		self.assertEqual(steps[0].response_id, "msg_1")
		self.assertEqual(steps[0].call_ids, ["toolu_1"])

	def test_a_sandbox_trace_without_ids_saves_both_fields_empty(self):
		steps = self._report(
			[
				{
					"role": "assistant",
					"content": "",
					"tool_calls": [{"name": "read_file", "arguments": {}, "result": {}, "status": "Success"}],
				},
			]
		)

		self.assertFalse(steps[0].response_id)
		self.assertFalse(steps[0].call_ids[0])
