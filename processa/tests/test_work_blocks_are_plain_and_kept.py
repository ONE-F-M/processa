import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_conversations.agui.stream import agent_event_stream
from processa.ai_agent_conversations.chat_persistence import create_conversation, save_bot_message, save_user_message
from processa.api.agui import conversation_history
from processa.processa_engine.agent_runtime.turn_signal import result_summary

TOOL_EVENTS = [
	{"type": "TOOL_CALL_START", "toolCallId": "c1", "toolCallName": "generate_process"},
	{"type": "TOOL_CALL_END", "toolCallId": "c1", "toolCallName": "generate_process", "summary": "done"},
]


class TestResultSummary(FrappeTestCase):
	def test_json_results_become_plain_text(self):
		cases = {
			'{"intent": "BPMN_MODIFIED", "response": "long"}': "bpmn modified",
			'{"documents": [1, 2]}': "2 documents",
			'{"error": "No such step"}': "No such step",
			"[1, 2, 3]": "3 items",
			"{}": "done",
			'{"cut off': "done",
			"found Leave Policy (Policy)\nmore": "found Leave Policy (Policy)",
			"": "",
		}
		for raw, expected in cases.items():
			self.assertEqual(result_summary(raw), expected, raw)


class TestOwnWorkBlockIsKept(FrappeTestCase):
	def _turn(self, agent_id: str) -> str:
		conversation = create_conversation("prosally", "Work block", frappe.session.user, commit=False)

		def fake_invoke(*args, **kwargs):
			save_user_message(conversation, "Draw leave approval")
			name = save_bot_message(conversation, "Drawn", metadata={"intent": "CLARIFY"})
			reply = {"type": "ONEFM_TURN_RESULT", "result": {"response": "Drawn", "message_name": name}}
			return {"streaming": True, "stream": iter([*TOOL_EVENTS, reply])}

		with patch("processa.api.a2a.invoke_agent", fake_invoke), patch.dict(
			"processa.ai_agent_conversations.agui.stream._CONTEXT_BUILDERS", clear=True
		), patch.dict("processa.ai_agent_conversations.agui.stream._REPLY_SHAPERS", clear=True):
			list(agent_event_stream(agent_id, "Draw leave approval", conversation))
		return conversation

	def test_a_reopened_chat_gets_the_work_block_before_its_reply(self):
		history = conversation_history(self._turn("prosally_agent"))
		self.assertEqual([entry["role"] for entry in history], ["user", "work", "assistant"])
		self.assertEqual([record["kind"] for record in history[1]["event_log"]], ["tool_start", "tool_end"])
		self.assertNotIn("work_log", json.dumps(history[2], default=str))

	def test_another_agent_keeps_no_work_block(self):
		history = conversation_history(self._turn("docu_agent"))
		self.assertEqual([entry["role"] for entry in history], ["user", "assistant"])
