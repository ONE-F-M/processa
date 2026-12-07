"""Temporary probe for WI-005242 - to be deleted."""

from __future__ import annotations

from processa.ai_agent_evals.tests import test_response_feedback as base
from processa.api import feedback


class TestTmpProbe(base.FeedbackFixture):
	def test_reasons_accept_a_json_string_from_the_wire(self):
		out = feedback.rate_response(
			self.reply.name, "Negative", reasons='["Wrong tone"]', comment="Wrong tone"
		)
		self.assertEqual(out["reasons"], ["Wrong tone"])

	def test_real_list_still_accepted_and_unknown_dropped(self):
		out = feedback.rate_response(
			self.reply.name, "Negative", reasons=["Inaccurate", "Made me sad"], comment="x"
		)
		self.assertEqual(out["reasons"], ["Inaccurate"])

	def test_positive_without_reasons_saves(self):
		out = feedback.rate_response(self.reply.name, "Positive")
		self.assertEqual(out["rating"], "Positive")
