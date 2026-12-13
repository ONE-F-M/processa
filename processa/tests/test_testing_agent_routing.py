"""Opus only for a pull request that is hard to test, and a retry on Opus only when Sonnet struggled. Plain unittest: no site."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import frappe

from processa.patches.v1_0 import testing_agent_routes_to_opus_only_when_hard as p

FIXTURES = Path(__file__).parent / "fixtures" / "testing_agent"
MEASURE = (FIXTURES / "measure_current.py.txt").read_text()
VERDICT = (FIXTURES / "verdict_current.py.txt").read_text()

UI = "AC{n} Given the list view, When it opens, Then the page shows button {n}"


def ui_criteria(count):
	return [UI.format(n=n) for n in range(1, count + 1)]


def run_measure(criteria, files=None, tasks=None, work_item="ITEM-1", points=3):
	"""Run the patched Measure the PR script with a fake pull request, fake A2A Tasks and a fake site."""
	files = files if files is not None else [("one_fm/api/a.py", 10, 5)]
	asked = []

	def get_all(doctype, **kw):
		if doctype == "A2A Task":
			asked.append(kw)
			return tasks or []
		return []

	def throw(message):
		raise AssertionError(message)

	fake = SimpleNamespace(
		throw=throw,
		get_cached_doc=lambda *a: SimpleNamespace(get_password=lambda *x, **y: ""),
		db=SimpleNamespace(get_value=lambda *a, **k: points),
		get_all=get_all,
		parse_json=frappe.parse_json,
	)
	pr = {"base": {"ref": "staging"}, "head": {"sha": "abc"}}
	pr_files = [{"filename": f, "additions": a, "deletions": d} for f, a, d in files]
	task_data = {
		"pr_url": "https://github.com/o/r/pull/1",
		"work_item": work_item,
		"criteria": criteria,
		"instruction": "Instruction.",
	}
	result = {}
	with mock.patch("frappe.integrations.utils.make_get_request", side_effect=[pr, pr_files]):
		exec(p.measure(MEASURE), {"frappe": fake, "task_data": task_data, "result": result})
	result["_asked"] = asked
	return result


def task(routing_reason="Sonnet: x", verdict=None, work_item="ITEM-1"):
	return SimpleNamespace(
		request_payload=json.dumps({"work_item": work_item}),
		result=json.dumps({"routing_reason": routing_reason, "verdict": verdict or []}),
	)


class TestMeasureTier(unittest.TestCase):
	def test_ac1_a_big_diff_with_11_testable_criteria_is_sonnet(self):
		r = run_measure(ui_criteria(11), files=[(f"one_fm/api/f{i}.py", 60, 0) for i in range(15)])
		self.assertEqual((r["lines_changed"], r["files_changed"]), (900, 15))
		self.assertEqual(r["review_tier"], "sonnet")
		self.assertTrue(r["routing_reason"].startswith("Sonnet:"))

	def test_ac2_twelve_testable_criteria_is_opus_and_the_reason_names_the_count(self):
		r = run_measure(ui_criteria(12))
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("12 testable criteria", r["routing_reason"])

	def test_ac2_unit_test_and_diff_only_criteria_are_not_counted(self):
		extra = ["AC12 A test covers the grouping", "AC13 The docstring names the fields", "AC14 A unit test checks it"]
		r = run_measure(ui_criteria(11) + extra)
		self.assertEqual(r["review_tier"], "sonnet")

	def test_ac3_more_than_1000_lines_is_opus_and_names_the_lines(self):
		r = run_measure(ui_criteria(2), files=[("one_fm/api/a.py", 1001, 0)])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("1001 lines changed", r["routing_reason"])

	def test_ac3_more_than_15_files_is_opus_and_names_the_files(self):
		r = run_measure(ui_criteria(2), files=[(f"one_fm/api/f{i}.py", 1, 0) for i in range(16)])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("16 files changed", r["routing_reason"])

	def test_ac4_a_needs_model_criterion_is_opus_and_names_it(self):
		r = run_measure(ui_criteria(1) + ["AC2 The model answers are correct"])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("AC2", r["routing_reason"])

	def test_ac4_a_process_map_criterion_is_opus_and_names_it(self):
		r = run_measure(ui_criteria(2) + ["AC3 The process map shows the new step"])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("AC3", r["routing_reason"])

	def test_ac5_an_accounts_payroll_or_stock_folder_is_opus_and_names_the_first_path(self):
		for folder in ("accounts", "payroll", "stock"):
			r = run_measure(ui_criteria(1), files=[("one_fm/api/a.py", 1, 0), (f"one_fm/{folder}/x.py", 1, 0)])
			self.assertEqual(r["review_tier"], "opus")
			self.assertIn(f"one_fm/{folder}/x.py", r["routing_reason"])

	def test_ac5_a_file_that_only_has_the_word_in_its_name_is_not_a_hit(self):
		r = run_measure(ui_criteria(1), files=[("one_fm/api/payroll_notes.py", 1, 0)])
		self.assertEqual(r["review_tier"], "sonnet")

	def test_ac6_a_previous_run_retried_on_opus_makes_this_one_opus(self):
		r = run_measure(ui_criteria(1), tasks=[task("Sonnet: x; escalated to Opus once: the Sonnet run ended with e")])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("previous run", r["routing_reason"])

	def test_ac6_a_previous_agent_failure_makes_this_one_opus(self):
		verdict = [{"result": "Could not test", "reason_kind": "agent_failure"}]
		r = run_measure(ui_criteria(1), tasks=[task(verdict=verdict)])
		self.assertEqual(r["review_tier"], "opus")
		self.assertIn("previous run", r["routing_reason"])

	def test_ac6_only_the_latest_run_of_the_same_work_item_counts(self):
		bad = task("Sonnet: x; escalated to Opus once: y")
		other = task("Sonnet: x; escalated to Opus once: y", work_item="ITEM-2")
		self.assertEqual(run_measure(ui_criteria(1), tasks=[task(), bad])["review_tier"], "sonnet")
		self.assertEqual(run_measure(ui_criteria(1), tasks=[other])["review_tier"], "sonnet")

	def test_ac6_the_lookup_is_for_this_work_items_testing_agent_runs(self):
		asked = run_measure(ui_criteria(1))["_asked"][0]["filters"]
		self.assertEqual(asked["agent_configuration"], ["like", "Testing Agent%"])
		self.assertIn("ITEM-1", asked["request_payload"][1])

	def test_ac7_the_old_signals_alone_no_longer_route_to_opus(self):
		files = [
			("one_fm/patches/v1_0/x.py", 1, 0),
			("one_fm/hooks.py", 1, 0),
			("one_fm/one_fm/doctype/a/a.json", 1, 0),
		]
		r = run_measure(ui_criteria(11), files=files, points=5)
		self.assertEqual(r["story_points"], 5)
		self.assertEqual(r["review_tier"], "sonnet")


class TestVerdict(unittest.TestCase):
	def run_verdict(self, script, error=None, with_specs=True, status="passed"):
		def get_all(doctype, **kw):
			filters = kw.get("filters", {})
			if "action" not in filters:
				return [frappe._dict(state="failed", result=None, action="x") for _ in range(3)]
			if filters["action"] == "run_specs" and with_specs:
				entries = [{"criterion": f"AC{n}", "status": status} for n in (1, 2)]
				return [frappe._dict(result=json.dumps({"results": entries}))]
			return []

		fake = SimpleNamespace(get_all=get_all, parse_json=frappe.parse_json)
		task_data = {
			"criteria": ["AC1 Then the page shows 1", "AC2 Then the page shows 2"],
			"review_tier": "sonnet",
			"routing_reason": "Sonnet: 2 testable criteria, 1 lines, 1 files",
			"test_sonnet_error_code": error,
		}
		result = {}
		exec(script, {"frappe": fake, "task_data": task_data, "result": result, "instance": SimpleNamespace(name="i")})
		return result

	def test_ac8_failed_sandbox_calls_alone_do_not_escalate(self):
		r = self.run_verdict(p.verdict(VERDICT))
		self.assertFalse(r["escalate"])
		self.assertNotIn("review_tier", r)

	def test_ac8_the_old_script_did_escalate_on_them(self):
		self.assertTrue(self.run_verdict(VERDICT)["escalate"])

	def test_ac9_an_error_code_escalates_with_its_reason(self):
		r = self.run_verdict(p.verdict(VERDICT), error="max_tokens")
		self.assertTrue(r["escalate"])
		self.assertTrue(r["routing_reason"].endswith("escalated to Opus once: the Sonnet run ended with max_tokens"))

	def test_ac9_half_or_more_criteria_untestable_for_its_own_reasons_escalates(self):
		r = self.run_verdict(p.verdict(VERDICT), with_specs=False)
		self.assertTrue(r["escalate"])
		self.assertIn("2 of 2 criteria could not be tested", r["routing_reason"])
		self.assertEqual(r["review_tier"], "opus")

	def test_a_fail_never_escalates(self):
		self.assertFalse(self.run_verdict(p.verdict(VERDICT), status="failed")["escalate"])


class TestPatch(unittest.TestCase):
	def test_measure_and_verdict_are_applied_once(self):
		for change, text in ((p.measure, MEASURE), (p.verdict, VERDICT)):
			new = change(text)
			self.assertTrue(new)
			compile(new, "script", "exec")
			self.assertIsNone(change(new))
			self.assertIsNone(change(""))

	def test_a_script_missing_an_expected_line_is_left_alone(self):
		self.assertIsNone(p.measure(MEASURE.replace('if story_points >= 5:', 'if story_points >= 6:')))
		self.assertIsNone(p.verdict(VERDICT.replace("_tool_errors += 1", "pass")))

	def test_ac10_effort_is_set_on_both_agents_and_their_cache_cleared(self):
		set_calls, cleared = [], []

		def get_value(doctype, name, field):
			return "id_" + name if field == "agent_id" else ""

		fake = SimpleNamespace(
			db=SimpleNamespace(
				exists=lambda *a: True,
				get_value=get_value,
				set_value=lambda d, n, f, v=None: set_calls.append((n, f, v)),
			),
			cache=SimpleNamespace(delete_value=cleared.append),
		)
		with mock.patch.object(p, "frappe", fake):
			p.execute()
		efforts = {n: v for n, f, v in set_calls if f == "effort"}
		self.assertEqual(efforts, {"Testing Agent - Sonnet": "Medium", "Testing Agent Opus": "High"})
		self.assertEqual(
			sorted(cleared), ["agent_config:id_Testing Agent - Sonnet", "agent_config:id_Testing Agent Opus"]
		)

	def test_an_effort_already_set_by_hand_is_kept(self):
		set_calls = []
		fake = SimpleNamespace(
			db=SimpleNamespace(
				exists=lambda *a: False,
				get_value=lambda *a: "High",
				set_value=lambda *a: set_calls.append(a),
			),
			cache=SimpleNamespace(delete_value=lambda k: None),
		)
		with mock.patch.object(p, "frappe", fake):
			p.execute()
		self.assertEqual(set_calls, [])

# Run by the Testing Agent acceptance suite.
