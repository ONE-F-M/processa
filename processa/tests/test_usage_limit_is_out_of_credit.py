# Copyright (c) 2026, one-fm and contributors
"""A provider's usage limit reply is treated as out of credit until the date it names."""

from types import SimpleNamespace
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry import model_health
from processa.api.server_scripts import turn_failure_text

LIMIT = (
	"Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'You have reached "
	"your specified API usage limits. You will regain access on 2099-01-01 at 00:00 UTC.'}, "
	"'request_id': 'req_011CiEpHLos2W3pXrW4ZfC2r'}"
)


class TestUsageLimitIsOutOfCredit(FrappeTestCase):
	def setUp(self):
		self.row = SimpleNamespace(
			enable_model=1,
			provider="Anthropic",
			health_status="Healthy",
			health_problem="",
			health_error_message="",
			health_alerted_problem="",
			health_failures=0,
		)

		def write(model, values):
			vars(self.row).update(values)
			return True

		for name, stub in (("health_row", lambda model: self.row), ("_write", write)):
			patcher = patch.object(model_health, name, side_effect=stub)
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_the_reply_names_the_date_and_hides_the_payload(self):
		reply = turn_failure_text("FAILED_MODEL_CALL", LIMIT)
		self.assertIn("usage limit", reply)
		self.assertIn("1 January 2099 at 00:00 UTC", reply)
		self.assertNotIn("request_id", reply)
		self.assertNotIn("req_", reply)

	def test_a_failed_run_blocks_the_model_and_a_key_check_does_not_clear_it(self):
		model_health.note_run_outcome("m", "FAILED_MODEL_CALL", LIMIT)
		model_health.record_success("m", source="Probe")
		self.assertEqual(self.row.health_status, "Unhealthy")
		self.assertEqual(self.row.health_problem, "NO_CREDIT")
		self.assertIn("1 January 2099", model_health.blocked_reason("m"))

	def test_administrators_are_alerted_once_and_told_to_raise_the_limit(self):
		model_health.note_run_outcome("m", "FAILED_MODEL_CALL", LIMIT)
		self.row.name, self.row.health_refused_runs, self.row.health_check_source = "m", 0, "Run"
		with (
			patch.object(model_health.frappe, "get_all", return_value=[self.row]),
			patch.object(model_health, "alert_recipients", return_value=["a@example.com"]),
			patch.object(model_health, "_deliver", return_value=["a@example.com"]) as deliver,
		):
			model_health.alert_unhealthy_models()
			model_health.alert_unhealthy_models()
		self.assertEqual(deliver.call_count, 1)
		self.assertIn("Raise the limit", deliver.call_args.args[2])

	def test_a_key_check_clears_it_once_the_date_has_passed(self):
		model_health.note_run_outcome("m", "FAILED_MODEL_CALL", LIMIT.replace("2099", "2020"))
		model_health.record_success("m", source="Probe")
		self.assertEqual(self.row.health_status, "Healthy")

	def test_saving_the_model_or_a_successful_run_clears_it_early(self):
		for source in ("Save", "Run"):
			model_health.note_run_outcome("m", "FAILED_MODEL_CALL", LIMIT)
			model_health.record_success("m", source=source)
			self.assertEqual(self.row.health_status, "Healthy")
