"""The Testing Agent Scoreboard report: cost per repository and week, the summary cards and the reasons note. Plain unittest: no site."""

import json
import unittest
from datetime import datetime
from unittest.mock import patch

from processa.agents_sandbox import scoreboard as sb
from processa.agents_sandbox.report.testing_agent_scoreboard import testing_agent_scoreboard as report

WEEK_A = datetime(2026, 12, 3)
WEEK_B = datetime(2026, 12, 10)


def task(instance, repo, when):
	return {"creation": when, "instance": instance, "request_payload": json.dumps({"target_app": repo}), "result": "{}"}


def row(repo, week, total, passed, own, cost=0.0, tokens=0):
	return {
		"repository": repo, "week": week, "total": total, "passed": passed, "pass": passed, "real_failure": 0,
		"could_not_test": total - passed, "environment": 0, "not_testable_here": 0, "agent_error": own, "container_lost": 0,
		"could_not_test_own": own, "could_not_test_own_share": own / (total - passed) if total - passed else 0.0,
		"cost": cost, "tokens": tokens,
	}


class TestCostByGroup(unittest.TestCase):
	def test_runs_are_summed_into_the_repository_and_week_of_their_task(self):
		tasks = [task("i1", "processa", WEEK_A), task("i2", "processa", WEEK_B), task("i3", "one_fm", WEEK_A)]
		runs = [
			{"instance": "i1", "estimated_cost": 0.5, "total_tokens": 100},
			{"instance": "i1", "estimated_cost": 0.25, "total_tokens": 50},
			{"instance": "i2", "estimated_cost": 1.0, "total_tokens": 10},
			{"instance": "i3", "estimated_cost": 2.0, "total_tokens": 20},
		]
		totals = sb.cost_by_group(tasks, runs)
		self.assertEqual(totals[("processa", "2026-W49")], {"cost": 0.75, "tokens": 150})
		self.assertEqual(totals[("processa", "2026-W50")], {"cost": 1.0, "tokens": 10})
		self.assertEqual(totals[("one_fm", "2026-W49")], {"cost": 2.0, "tokens": 20})

	def test_a_run_of_another_instance_and_a_missing_cost_add_nothing(self):
		totals = sb.cost_by_group(
			[task("i1", "processa", WEEK_A)],
			[{"instance": "other", "estimated_cost": 9.0, "total_tokens": 9}, {"instance": "i1", "estimated_cost": None, "total_tokens": None}],
		)
		self.assertEqual(totals, {("processa", "2026-W49"): {"cost": 0.0, "tokens": 0}})

	def test_no_tasks_is_no_cost(self):
		self.assertEqual(sb.cost_by_group([], [{"instance": "i1", "estimated_cost": 1.0}]), {})


class TestRowsAndSummary(unittest.TestCase):
	def test_the_own_fault_share_is_shown_as_a_percent(self):
		self.assertEqual(report.row_for(row("processa", "2026-W50", 12, 0, 11))["own_share"], 11 / 12 * 100)

	def test_the_cards_total_the_visible_rows(self):
		cards = {c["label"]: c["value"] for c in report.summary_for([report.row_for(row("a", "w1", 10, 6, 2, 1.0)), report.row_for(row("b", "w1", 10, 4, 4, 0.5))])}
		self.assertEqual(cards["Criteria"], 20)
		self.assertEqual(cards["Passed"], 10)
		self.assertEqual(cards["Could Not Test, Run's Own Fault"], "60%")
		self.assertEqual(cards["Cost (USD)"], 1.5)

	def test_no_rows_do_not_divide_by_zero(self):
		cards = {c["label"]: c["value"] for c in report.summary_for([])}
		self.assertEqual(cards["Could Not Test, Run's Own Fault"], "0%")
		self.assertEqual(cards["Criteria"], 0)


class TestReasonsMessage(unittest.TestCase):
	def test_reasons_are_listed_with_their_count_and_work_items_and_escaped(self):
		html = report.reasons_message([{"cause": "agent_error", "reason": "<b>No spec ran</b>", "count": 3, "work_items": ["item-a", "item-b"]}])
		self.assertIn("3 x Agent Error", html)
		self.assertIn("item-a, item-b", html)
		self.assertIn("&lt;b&gt;No spec ran&lt;/b&gt;", html)
		self.assertNotIn("<b>No spec ran</b>", html)

	def test_no_reasons_is_no_note(self):
		self.assertEqual(report.reasons_message([]), "")


class TestExecute(unittest.TestCase):
	data = {"rows": [row("processa", "2026-W50", 12, 0, 11, 0.25, 1000), row("one_fm", "2026-W50", 9, 3, 0)], "common_reasons": []}

	def run_report(self, filters):
		with patch.object(sb, "scoreboard_with_cost", return_value=self.data) as scoreboard_with_cost:
			columns, rows, message, chart, cards = report.execute(filters)
		return scoreboard_with_cost, columns, rows, cards

	def test_the_default_window_is_thirty_days_and_every_repository_shows(self):
		scoreboard_with_cost, _columns, rows, _cards = self.run_report(None)
		scoreboard_with_cost.assert_called_once_with(30)
		self.assertEqual([r["repository"] for r in rows], ["processa", "one_fm"])

	def test_a_repository_filter_keeps_only_that_repository_and_the_days_are_passed_on(self):
		scoreboard_with_cost, _columns, rows, cards = self.run_report({"days": "7", "repository": "processa"})
		scoreboard_with_cost.assert_called_once_with(7)
		self.assertEqual([r["repository"] for r in rows], ["processa"])
		self.assertEqual({c["label"]: c["value"] for c in cards}["Cost (USD)"], 0.25)

	def test_every_column_has_a_unique_fieldname_that_the_rows_carry(self):
		_called, columns, rows, _cards = self.run_report(None)
		names = [c["fieldname"] for c in columns]
		self.assertEqual(len(names), len(set(names)))
		for name in names:
			self.assertIn(name, rows[0])
