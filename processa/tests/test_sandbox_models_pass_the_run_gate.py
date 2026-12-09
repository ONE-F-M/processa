"""A sandbox model is made switched off, and a run on it must still start: its calls go to the stub or the live proxy, never a provider."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from processa.agents_sandbox import baseline
from processa.ai_agent_registry import model_health


def blocked(**row):
	with patch.object(model_health, "health_row", return_value=SimpleNamespace(**row)):
		return model_health.blocked_reason("Some Model")


class TestSandboxModelsPassTheRunGate(unittest.TestCase):
	def test_a_switched_off_model_on_the_sandbox_provider_may_run(self):
		self.assertIsNone(blocked(enable_model=0, provider=baseline.PROVIDER, health_status=""))

	def test_a_switched_off_model_on_any_other_provider_is_still_refused(self):
		self.assertIn("switched off", blocked(enable_model=0, provider="Anthropic", health_status=""))

	def test_a_model_with_no_provider_recorded_is_still_refused_when_switched_off(self):
		self.assertIn("switched off", blocked(enable_model=0, health_status=""))

	def test_an_unhealthy_model_on_another_provider_is_still_refused(self):
		reason = blocked(enable_model=1, provider="Anthropic", health_status="Unhealthy", health_problem="NO_CREDIT")
		self.assertIn("out of credit", reason)

	def test_the_health_row_asks_for_the_provider(self):
		self.assertIn("provider", model_health._HEALTH_FIELDS)
