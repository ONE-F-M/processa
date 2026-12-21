# Copyright (c) 2026, one-fm and contributors
"""How long a chat turn is waited for: a turn delegated from a ProsAlly conversation gets its step job's budget."""

import time
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a.step_jobs import STEP_JOB_TIMEOUT
from processa.processa_engine.agent_runtime import turn_signal


class TestDelegatedTurnWait(FrappeTestCase):
	def seconds_waited_for(self, delegated: bool, timeout: float = 300) -> float:
		"""The wait the turn signal would block for, read from the deadline it hands to the queue."""
		seen = []

		def pop(key, deadline):
			seen.append(deadline - time.monotonic())

		flags = {turn_signal.DELEGATED_SINK_FLAG: lambda event: None} if delegated else {}
		with patch.dict(frappe.flags, flags), patch.object(turn_signal, "_pop_before", side_effect=pop):
			turn_signal.wait("INST-1", timeout)
		return seen[0]

	def test_a_delegated_turn_waits_for_the_step_job_budget(self):
		self.assertAlmostEqual(self.seconds_waited_for(True), turn_signal.DELEGATED_WAIT_SECONDS, delta=2)

	def test_an_ordinary_chat_turn_keeps_its_wait(self):
		self.assertAlmostEqual(self.seconds_waited_for(False), 300, delta=2)

	def test_the_delegated_wait_ends_before_the_step_job_does(self):
		self.assertLess(turn_signal.DELEGATED_WAIT_SECONDS, STEP_JOB_TIMEOUT)
