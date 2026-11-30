# Copyright (c) 2026, one-fm and contributors
"""A long run shows progress, a timeout and an empty account say so plainly, and a drained account blocks the run first."""

from types import SimpleNamespace
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry import model_health
from processa.api.server_scripts import turn_failure_text

LOW_BALANCE = "Your credit balance is too low to access the Anthropic API."


class TestLongRunMessages(FrappeTestCase):
	def test_a_timeout_says_what_is_kept_and_how_to_carry_on(self):
		text = turn_failure_text("TIMEOUT", "")

		self.assertIn("already saved is kept", text)
		self.assertIn("go ahead", text)

	def test_a_low_balance_is_told_in_plain_words(self):
		text = turn_failure_text("FAILED_MODEL_CALL", LOW_BALANCE)

		self.assertIn("out of credit", text)
		self.assertNotIn("rejected the request", text)


class TestLowBalanceHealth(FrappeTestCase):
	def test_a_low_balance_counts_as_a_failure_of_its_own_kind(self):
		self.assertTrue(model_health.is_credential_failure("FAILED_MODEL_CALL", LOW_BALANCE))
		self.assertEqual(model_health.failure_kind("FAILED_MODEL_CALL", LOW_BALANCE), "NO_CREDIT")

	def test_an_ordinary_failure_is_not_a_billing_failure(self):
		self.assertFalse(model_health.is_billing_failure("503 Service Unavailable"))

	def test_a_new_run_on_a_drained_account_is_refused_before_it_starts(self):
		row = SimpleNamespace(enable_model=1, health_status="Unhealthy", health_problem="NO_CREDIT")
		with patch.object(model_health, "health_row", return_value=row):
			reason = model_health.blocked_reason("Claude")

		self.assertIn("out of credit", reason)
		self.assertIn("top it up", reason)
