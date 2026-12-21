# Copyright (c) 2026, one-fm and contributors
"""How long a chat turn is waited for: a turn delegated from a ProsAlly conversation gets its step job's budget."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import server_scripts
from processa.processa_engine.agent_runtime import turn_signal


class TestDelegatedTurnWait(FrappeTestCase):
	def wait_seconds(self, delegated: bool) -> float:
		flags = {"bpmn_force_ai_parking": True}
		if delegated:
			flags[turn_signal.DELEGATED_SINK_FLAG] = lambda event: None
		with (
			patch.dict(frappe.flags, flags),
			patch.object(frappe.db, "commit"),
			patch.object(server_scripts, "_latest_bot_message", return_value=[]),
			patch.object(turn_signal, "wait") as wait,
		):
			server_scripts._wait_for_worker_reply("INST-1", "CONV-1", None)
		return wait.call_args.args[1]

	def test_a_delegated_turn_waits_for_the_step_job_budget(self):
		self.assertEqual(self.wait_seconds(True), server_scripts.DELEGATED_TURN_WAIT_SECONDS)
		self.assertGreater(server_scripts.DELEGATED_TURN_WAIT_SECONDS, server_scripts.CHAT_TURN_WAIT_SECONDS)

	def test_an_ordinary_chat_turn_keeps_its_wait(self):
		self.assertEqual(self.wait_seconds(False), server_scripts.CHAT_TURN_WAIT_SECONDS)

	def test_the_delegated_wait_ends_before_the_step_job_does(self):
		from processa.a2a.step_jobs import STEP_JOB_TIMEOUT

		self.assertLess(server_scripts.DELEGATED_TURN_WAIT_SECONDS, STEP_JOB_TIMEOUT)
