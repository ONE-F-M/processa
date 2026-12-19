# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Agents publish their tool steps, reasoning and progress as they happen; a delegated turn keeps a log."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a import live_events, step_jobs
from processa.a2a.tests.test_a2a_local import LocalDelegationCase
from processa.a2a.tests.test_delegated_turn_context import no_map_starts
from processa.a2a.tests.test_step_jobs import OWNER, STEP_ONE, make_owner
from processa.ai_agent_conversations.chat_persistence import create_conversation
from processa.patches.v1_0 import agents_publish_stage_progress_and_thinking as stage_patch
from processa.processa_engine.agent_runtime import turn_signal
from processa.processa_engine.agent_runtime.llm_types import StepResult, StepToolCall, ToolSpec
from processa.processa_engine.agent_runtime.step_loop import run_agent_loop


class ScriptedAdapter:
	def __init__(self, steps):
		self.steps = list(steps)

	async def step(self, system, transcript, tools=None, max_tokens=16384, **kwargs):
		return self.steps.pop(0)


def run_turn(steps, tools):
	adapter = ScriptedAdapter(steps)
	return asyncio.run(
		run_agent_loop(adapter, system="sys", user="go", tools=tools, max_tokens=100, max_turns=10)
	)


INSTANCE = "ZZ-LIVE-EVENTS"


def capture():
	"""Point live events at a test instance; the returned function drains what the turn published."""
	turn_signal.clear(INSTANCE)
	frappe.flags[turn_signal.LIVE_TEXT_INSTANCE_FLAG] = INSTANCE

	def drain():
		turn_signal.publish(INSTANCE)
		return list(turn_signal.consume(INSTANCE, 2))

	return drain


class TestStepLoopEvents(FrappeTestCase):
	def tearDown(self):
		frappe.flags[turn_signal.LIVE_TEXT_INSTANCE_FLAG] = None
		turn_signal.clear(INSTANCE)

	def test_a_tool_call_publishes_a_start_then_an_end_with_a_summary_and_the_time(self):
		drain = capture()
		tool = ToolSpec(fn=lambda **kw: "5 fields\nsecond line", name="read_form", description="read")
		call = StepToolCall(id="c1", name="read_form", arguments={})
		run_turn([StepResult(tool_calls=[call]), StepResult(content="done")], [tool])
		events = drain()
		tools = [e for e in events if e["type"] in (turn_signal.TOOL_START_EVENT, turn_signal.TOOL_END_EVENT)]
		self.assertEqual([e["type"] for e in tools], ["TOOL_CALL_START", "TOOL_CALL_END"])
		self.assertEqual(tools[1]["toolCallName"], "read_form")
		self.assertEqual(tools[1]["summary"], "5 fields")
		self.assertIsInstance(tools[1]["elapsedMs"], int)

	def test_a_failing_tool_still_publishes_its_end(self):
		drain = capture()

		def boom(**kw):
			raise RuntimeError("kaboom")

		tool = ToolSpec(fn=boom, name="breaker", description="fails")
		call = StepToolCall(id="c1", name="breaker", arguments={})
		run_turn([StepResult(tool_calls=[call]), StepResult(content="done")], [tool])
		end = [e for e in drain() if e["type"] == "TOOL_CALL_END"][0]
		self.assertIn("kaboom", end["summary"])

	def test_a_thinking_block_is_published_with_its_text_and_a_redacted_one_with_a_fixed_line(self):
		drain = capture()
		thinking = [
			{"type": "thinking", "thinking": "the form needs a date field", "signature": "s"},
			{"type": "redacted_thinking", "data": "x"},
		]
		run_turn([StepResult(content="done", thinking=thinking)], [])
		texts = [e["value"]["text"] for e in drain() if e.get("name") == turn_signal.REASONING_EVENT]
		self.assertEqual(texts, ["the form needs a date field", "Reasoning hidden by the model"])

	def test_a_turn_with_no_thinking_publishes_no_reasoning(self):
		drain = capture()
		run_turn([StepResult(content="done")], [])
		self.assertEqual([e for e in drain() if e.get("name") == turn_signal.REASONING_EVENT], [])


class TestDelegatedEvents(LocalDelegationCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(no_map_starts())
		self.addCleanup(frappe.set_user, "Administrator")
		self.parent = create_conversation("ProsAlly", "Draw it", make_owner(), commit=False)
		frappe.db.set_value("Chat Conversation", self.parent, "owner", OWNER)
		with patch("processa.a2a.step_jobs.frappe.enqueue"):
			self.task = step_jobs.delegate_step(
				self.parent, self.worker.name, STEP_ONE, "write it", delegating_agent=self.orchestrator.name
			)
		self.payload = frappe.parse_json(self.task.request_payload)

	def scope(self):
		return live_events.scope_for(self.task, self.payload, "logix_agent", "write it")

	def worker_publishes(self, *publish):
		"""What the worker's job puts on the turn's list, then the end marker, read by the waiting job."""
		turn_signal.clear(INSTANCE)
		frappe.flags[turn_signal.LIVE_TEXT_INSTANCE_FLAG] = INSTANCE
		self.addCleanup(frappe.flags.pop, turn_signal.LIVE_TEXT_INSTANCE_FLAG, None)
		for call in publish:
			call()
		turn_signal.publish(INSTANCE)
		frappe.flags[turn_signal.LIVE_TEXT_INSTANCE_FLAG] = None

	def wait_in_scope(self):
		with self.scope():
			turn_signal.wait(INSTANCE, 2)

	def test_events_go_only_to_the_owner_and_carry_the_agent_step_brief_and_task(self):
		self.worker_publishes(
			lambda: turn_signal.publish_tool_event("start", "c1", "read_form"),
			lambda: turn_signal.publish_progress("Writing the script"),
		)
		with patch("processa.a2a.live_events.frappe.publish_realtime") as realtime:
			self.wait_in_scope()
		self.assertEqual([c.args[1]["event"]["kind"] for c in realtime.call_args_list], ["status", "tool_start", "progress", "status"])
		for call in realtime.call_args_list:
			self.assertEqual(call.args[0], live_events.DELEGATED_EVENT)
			self.assertEqual(call.kwargs["user"], OWNER)
			message = call.args[1]
			self.assertEqual(message["agent"], "logix_agent")
			self.assertEqual(message["step"], {"element_id": "Task_1", "element_name": "Check visit"})
			self.assertEqual((message["brief"], message["task"]), ("write it", self.task.name))
			self.assertEqual(message["conversation"], self.parent)
		states = [c.args[1]["event"] for c in realtime.call_args_list if c.args[1]["event"]["kind"] == "status"]
		self.assertEqual([e["state"] for e in states], ["working", "done"])
		self.assertIn("elapsedMs", states[1])

	def test_a_name_only_tool_announcement_is_not_forwarded_again(self):
		self.worker_publishes(lambda: turn_signal.emit({"type": "TOOL_CALL_START", "toolCallName": "read_form"}))
		with patch("processa.a2a.live_events.frappe.publish_realtime") as realtime:
			self.wait_in_scope()
		self.assertEqual([c.args[1]["event"]["kind"] for c in realtime.call_args_list], ["status", "status"])

	def test_text_deltas_are_not_forwarded_or_logged(self):
		self.worker_publishes(lambda: turn_signal.emit({"type": "TEXT_MESSAGE_CONTENT", "delta": "hello"}))
		with patch("processa.a2a.live_events.frappe.publish_realtime") as realtime:
			self.wait_in_scope()
		self.assertEqual([c.args[1]["event"]["kind"] for c in realtime.call_args_list], ["status", "status"])

	def test_the_full_log_is_saved_when_the_turn_fails(self):
		self.worker_publishes(
			lambda: turn_signal.publish_tool_event("start", "c1", "read_form"),
			lambda: turn_signal.publish_reasoning([{"type": "thinking", "thinking": "hmm"}]),
		)
		with patch("processa.a2a.live_events.frappe.publish_realtime"):
			with self.assertRaises(RuntimeError), self.scope():
				turn_signal.wait(INSTANCE, 2)
				raise RuntimeError("turn failed")
		saved = frappe.parse_json(frappe.db.get_value("A2A Task", self.task.name, "event_log"))
		self.assertEqual([entry["kind"] for entry in saved], ["status", "tool_start", "reasoning", "status"])
		self.assertEqual(saved[2]["text"], "hmm")
		self.assertEqual((saved[3]["state"], saved[3]["reason"]), ("failed", "turn failed"))

	def test_a_turn_that_is_not_delegated_from_a_conversation_publishes_and_saves_nothing(self):
		self.worker_publishes(lambda: turn_signal.publish_progress("Writing the script"))
		with patch("processa.a2a.live_events.frappe.publish_realtime") as realtime:
			with live_events.scope_for(self.task, {}, "logix_agent", "write it"):
				turn_signal.wait(INSTANCE, 2)
		realtime.assert_not_called()
		self.assertFalse(frappe.db.get_value("A2A Task", self.task.name, "event_log"))

	def test_the_sink_is_removed_when_the_turn_ends(self):
		with patch("processa.a2a.live_events.frappe.publish_realtime"), self.scope():
			pass
		self.assertFalse(frappe.flags.get(turn_signal.DELEGATED_SINK_FLAG))


class TestRelaySkipsToolCallsItAlreadyStreamed(FrappeTestCase):
	def test_live_tool_events_mark_the_turn_so_they_are_not_emitted_again(self):
		from ag_ui.encoder import EventEncoder

		from processa.ai_agent_conversations.agui import stream as agui_stream

		def child():
			yield {"type": "TOOL_CALL_START", "toolCallId": "c1", "toolCallName": "read_form"}
			yield {"type": "TOOL_CALL_END", "toolCallId": "c1", "summary": "ok", "elapsedMs": 3}

		state = {}
		out = list(agui_stream._relay_child_stream(child(), EventEncoder(), "MSG-1", state=state))
		self.assertTrue(state["tools_streamed"])
		self.assertEqual(len([line for line in out if "TOOL_CALL_END" in line]), 1)
		self.assertTrue([line for line in out if '"summary": "ok"' in line])


class TestStageProgressPatch(FrappeTestCase):
	saved = False

	def make_script(self, text):
		return SimpleNamespace(script=text, saved=False, save=lambda **kw: setattr(self, "saved", True))

	def run_patch(self, text):
		doc = self.make_script(text)
		with patch.object(stage_patch.frappe, "get_doc", return_value=doc):
			stage_patch._add_progress_line("Docu Tool Review Schema", "tools=_reviewer_tools", "Reviewing the schema")
		return doc

	def test_a_progress_line_is_added_before_the_model_call_with_its_indent(self):
		doc = self.run_patch("if x:\n    draft = run_sync(a.complete(tools=_reviewer_tools))\n")
		self.assertIn('    turn_signal.publish_progress("Reviewing the schema")\n    draft', doc.script)
		self.assertTrue(self.saved)

	def test_a_script_that_already_has_the_line_is_left_alone(self):
		doc = self.run_patch('turn_signal.publish_progress("x")\nrun_sync(a.complete(tools=_reviewer_tools))\n')
		self.assertFalse(self.saved)
		self.assertEqual(doc.script.count("publish_progress"), 1)

	def test_a_script_without_exactly_one_model_call_is_logged_and_left_alone(self):
		with patch.object(stage_patch.frappe, "log_error") as log_error:
			doc = self.run_patch("run_sync(a.complete(tools=_reviewer_tools))\nrun_sync(b.complete(tools=_reviewer_tools))\n")
		log_error.assert_called_once()
		self.assertFalse(self.saved)
		self.assertNotIn("publish_progress", doc.script)

	def test_execute_edits_every_script_a_pattern_matches_and_skips_agents_that_do_not_exist(self):
		with patch.object(stage_patch.frappe, "get_all", return_value=["Docu Tool Review Schema"]), \
			patch.object(stage_patch, "_add_progress_line") as add_line, \
			patch.object(stage_patch.frappe.db, "exists", return_value=False), \
			patch.object(stage_patch, "_set_thinking_budget") as set_budget:
			stage_patch.execute()
		self.assertEqual(add_line.call_count, len(stage_patch.STAGES))
		set_budget.assert_not_called()

	def test_the_thinking_budget_lifts_max_tokens_above_it_and_leaves_a_large_one_alone(self):
		with patch.object(stage_patch.frappe.db, "get_value", return_value=(1024, "docu_agent")), \
			patch.object(stage_patch.frappe.db, "set_value") as set_value, \
			patch.object(stage_patch.frappe.cache, "delete_value"):
			stage_patch._set_thinking_budget("Docu Agent", 1025)
		self.assertEqual(set_value.call_args.args[2], {"thinking_budget_tokens": 1025, "max_tokens": 5121})
		with patch.object(stage_patch.frappe.db, "get_value", return_value=(16384, "prosally_agent")), \
			patch.object(stage_patch.frappe.db, "set_value") as set_value, \
			patch.object(stage_patch.frappe.cache, "delete_value"):
			stage_patch._set_thinking_budget("prosally", 4000)
		self.assertEqual(set_value.call_args.args[2], {"thinking_budget_tokens": 4000})
