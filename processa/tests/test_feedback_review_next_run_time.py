"""The feedback review timer waits for the next 05:00 UTC, written with a +00:00 suffix."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import deep_inspect_script
from processa.patches.v1_0 import add_feedback_review_next_run_time as patch_module


def _run(now: dt.datetime) -> dict:
	"""Run the script body as the engine does, with the clock fixed at `now` (UTC)."""

	class FixedDatetime(dt.datetime):
		@classmethod
		def utcnow(cls):
			return now

	utils = SimpleNamespace(datetime=SimpleNamespace(datetime=FixedDatetime, timedelta=dt.timedelta))
	result: dict = {}
	code = (patch_module.DATA / "feedback_review_next_run_time.py").read_text()
	exec(code, {"frappe": SimpleNamespace(utils=utils), "result": result})
	return result


class TestNextRunTime(FrappeTestCase):
	def test_after_05_utc_it_waits_until_05_the_next_day(self):
		out = _run(dt.datetime(2026, 12, 8, 10, 0, 0))
		self.assertEqual(out["next_run_at"], "2026-12-09T05:00:00+00:00")

	def test_before_05_utc_it_waits_until_05_the_same_day(self):
		out = _run(dt.datetime(2026, 12, 8, 4, 30, 0))
		self.assertEqual(out["next_run_at"], "2026-12-08T05:00:00+00:00")

	def test_at_exactly_05_utc_it_waits_for_the_next_day(self):
		out = _run(dt.datetime(2026, 12, 8, 5, 0, 0))
		self.assertEqual(out["next_run_at"], "2026-12-09T05:00:00+00:00")

	def test_the_value_crosses_a_month_end_and_always_ends_in_utc_offset(self):
		out = _run(dt.datetime(2026, 12, 31, 23, 59, 59))
		self.assertEqual(out["next_run_at"], "2027-01-01T05:00:00+00:00")
		self.assertTrue(out["next_run_at"].endswith("+00:00"))

	def test_the_script_passes_the_validator_the_engine_runs(self):
		code = (patch_module.DATA / "feedback_review_next_run_time.py").read_text()
		self.assertEqual(deep_inspect_script(code), [])


class TestNextRunTimePatch(FrappeTestCase):
	def test_the_patch_creates_an_api_script_and_a_second_run_changes_nothing(self):
		patch_module.execute()
		row = frappe.db.get_value(
			"Server Script", patch_module.NAME, ["script_type", "api_method", "script"], as_dict=True
		)
		self.assertEqual(row.script_type, "API")
		self.assertEqual(row.api_method, patch_module.API_METHOD)
		patch_module.execute()
		self.assertEqual(frappe.db.get_value("Server Script", patch_module.NAME, "script"), row.script)

	def test_the_patch_restores_an_edited_script(self):
		patch_module.execute()
		frappe.db.set_value("Server Script", patch_module.NAME, "script", "result['x'] = 1")
		patch_module.execute()
		code = (patch_module.DATA / "feedback_review_next_run_time.py").read_text()
		self.assertEqual(frappe.db.get_value("Server Script", patch_module.NAME, "script"), code)
