# Copyright (c) 2026, one-fm and contributors
# Each AI Agent tool call is recorded in the AI Agent Step's
# ai_agent_tool_call child table (tool_source = diagram_task).

from __future__ import annotations

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from unittest.mock import patch

from processa.processa_engine.agent_runtime.executor import ErrorCode, ExecutorResult, TokenUsage
from processa.processa_engine.agent_runtime.llm_types import ToolCallRecord, TurnRecord

TASK_CFG = {
	"serviceType": "ai_agent",
	"aiProvider": "",
	"aiModel": "gpt-4o",
	"aiUserPrompt": "Do it.",
	"aiOutputVariable": "agent_out",
	"aiToolShapes": json.dumps([{"bpmn_id": "lookup", "serverScript": "S1"}]),
}
TOOL_TURN = TurnRecord(
	role="tool",
	turn_no=1,
	tool_calls=[ToolCallRecord(name="lookup", arguments={"x": 1}, result='{"ok": true}')],
)
ANSWER_TURN = TurnRecord(role="assistant", content="done", turn_no=2)


class TestAgentShapeRecording(FrappeTestCase):
	def setUp(self):
		self.instance = frappe.get_doc(
			{
				"doctype": "BPMN Process Instance",
				"process_id": f"test-{frappe.generate_hash(length=6)}",
				"status": "Active",
			}
		)
		self.instance.flags.ignore_mandatory = True
		self.instance.insert(ignore_permissions=True, ignore_mandatory=True)
		self.bpmn_id = "Agent_1"
		self.task = frappe._dict(
			{"data": {}, "task_spec": frappe._dict({"name": self.bpmn_id, "description": "Agent"})}
		)

	def test_tool_calls_recorded_with_diagram_source(self):
		from processa.processa_engine.dispatch import ai_agent

		task_cfg = {
			"serviceType": "ai_agent",
			"aiProvider": "",
			"aiModel": "gpt-4o",
			"aiUserPrompt": "Do it.",
			"aiOutputVariable": "agent_out",
			"aiToolShapes": json.dumps([{"bpmn_id": "lookup", "serverScript": "S1"}]),
		}
		result = ExecutorResult(
			output="done",
			error_code=ErrorCode.SUCCESS,
			token_usage=TokenUsage(prompt_tokens=5, completion_tokens=3, total_tokens=8),
			trace=[
				{"role": "tool", "content": "", "tool_calls": [
					{"name": "lookup", "arguments": {"x": 1}, "result": '{"ok": true}'}
				]},
				{"role": "assistant", "content": "done", "tool_calls": []},
			],
		)

		def fake_run(_self, config, context):
			return result

		with patch("processa.processa_engine.agent_runtime.direct_api.DirectApiExecutor.run", new=fake_run):
			ai_agent.dispatch_ai_agent(self.instance, self.task, task_cfg, self.bpmn_id)

		runs = frappe.get_all(
			"AI Agent Run",
			filters={"instance": self.instance.name, "bpmn_id": self.bpmn_id},
			pluck="name",
		)
		self.assertEqual(len(runs), 1)

		steps = frappe.get_all("AI Agent Step", filters={"run": runs[0]}, pluck="name")
		self.assertTrue(steps)

		tool_calls = frappe.get_all(
			"AI Agent Tool Call",
			filters={"parent": ["in", steps], "tool_name": "lookup"},
			fields=["tool_name", "tool_source", "status"],
		)
		self.assertEqual(len(tool_calls), 1)
		self.assertEqual(tool_calls[0].tool_source, "diagram_task")
		self.assertEqual(tool_calls[0].status, "Success")

	def _steps(self):
		return frappe.get_all(
			"AI Agent Step",
			filters={"run": ["in", frappe.get_all("AI Agent Run", {"instance": self.instance.name}, pluck="name")]},
			fields=["role", "content", "step_index"],
			order_by="step_index asc",
		)

	def _dispatch(self, fake_run):
		from processa.processa_engine.dispatch import ai_agent

		with (
			patch("processa.processa_engine.agent_runtime.direct_api.DirectApiExecutor.run", new=fake_run),
			patch("processa.ai_agent_registry.model_health.refuse_new_run", return_value=None),
		):
			ai_agent.dispatch_ai_agent(self.instance, self.task, dict(TASK_CFG), self.bpmn_id)

	def test_each_turn_is_saved_when_it_ends_and_never_twice(self):
		from dataclasses import asdict

		seen = []

		def fake_run(_self, config, context):
			config.on_turn(TOOL_TURN)
			seen.append([s.role for s in self._steps()])
			config.on_turn(ANSWER_TURN)
			seen.append([s.role for s in self._steps()])
			return ExecutorResult(
				output="done", error_code=ErrorCode.SUCCESS, trace=[asdict(TOOL_TURN), asdict(ANSWER_TURN)]
			)

		with patch("frappe.publish_realtime") as publish:
			self._dispatch(fake_run)

		self.assertEqual(seen, [["system", "user", "tool"], ["system", "user", "tool", "assistant"]])
		self.assertEqual([s.step_index for s in self._steps()], [1, 2, 3, 4])
		run_events = [c for c in publish.call_args_list if c.args[0] == "ai_agent_run_step"]
		self.assertEqual(len(run_events), 4)
		self.assertEqual(run_events[0].kwargs["doctype"], "AI Agent Run")

	def test_steps_saved_before_a_failure_are_kept(self):
		def fake_run(_self, config, context):
			config.on_turn(TOOL_TURN)
			raise RuntimeError("provider went away")

		self._dispatch(fake_run)

		self.assertEqual([s.role for s in self._steps()], ["system", "user", "tool"])
		self.assertEqual(
			frappe.db.get_value("AI Agent Run", {"instance": self.instance.name}, "status"), "Error"
		)

	def test_a_turn_that_could_not_be_saved_live_is_written_after_the_loop(self):
		from dataclasses import asdict

		from processa.ai_agent_observability import observability

		seen = []

		def fake_run(_self, config, context):
			with patch.object(observability, "record_selector_turns", return_value=0):
				config.on_turn(TOOL_TURN)
			config.on_turn(ANSWER_TURN)
			seen.append([s.role for s in self._steps()])
			return ExecutorResult(
				output="done", error_code=ErrorCode.SUCCESS, trace=[asdict(TOOL_TURN), asdict(ANSWER_TURN)]
			)

		self._dispatch(fake_run)

		self.assertEqual(seen, [["system", "user"]])
		self.assertEqual([s.role for s in self._steps()], ["system", "user", "tool", "assistant"])

	def test_a_live_save_that_fails_after_writing_the_step_does_not_write_it_twice(self):
		from dataclasses import asdict

		from processa.ai_agent_observability import observability

		def fake_run(_self, config, context):
			with patch.object(observability, "update_selector_run_rollups", side_effect=RuntimeError("lock wait")):
				config.on_turn(TOOL_TURN)
			config.on_turn(ANSWER_TURN)
			return ExecutorResult(
				output="done", error_code=ErrorCode.SUCCESS, trace=[asdict(TOOL_TURN), asdict(ANSWER_TURN)]
			)

		self._dispatch(fake_run)

		self.assertEqual([s.role for s in self._steps()], ["system", "user", "tool", "assistant"])
