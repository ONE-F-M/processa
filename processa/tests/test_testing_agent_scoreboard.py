"""The Testing Agent scoreboard groups sample verdicts by repository, week and cause. Plain unittest, except TestGetCauses which needs a test site."""

import json
import unittest
from datetime import datetime

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.agents_sandbox import scoreboard as sb


def task(repo, when, work_item, verdict, instance="I1"):
	return {"creation": when, "instance": instance, "request_payload": json.dumps({"target_app": repo, "work_item": work_item}),
		"result": json.dumps({"verdict": verdict})}


def v(result, kind=None, reason="r"):
	return {"criterion": "AC", "result": result, "reason": reason, **({"reason_kind": kind} if kind else {})}


W49, W50 = datetime(2026, 12, 3), datetime(2026, 12, 10)


class TestCause(unittest.TestCase):
	def test_each_result_maps_to_one_cause(self):
		cases = [(v("Pass"), "passed"), (v("Fail"), "real_failure"), (v("Could not test", "environment"), "environment"),
			(v("Could not test", "not_testable"), "not_testable_here"), (v("Could not test", "agent_failure"), "agent_error")]
		for entry, cause in cases:
			self.assertEqual(sb.cause_of(entry), cause)
		self.assertEqual(sb.cause_of(v("Could not test", "agent_failure"), container_lost=True), "container_lost")
		self.assertEqual(sb.cause_of(v("Fail"), container_lost=True), "real_failure")  # only a no-result is blamed on the lost container

	def test_no_model_is_not_testable_here_even_with_an_environment_kind(self):
		self.assertEqual(sb.cause_of(v("Could not test", "environment", "environment: no model in the sandbox")), "not_testable_here")

	def test_an_old_verdict_without_a_kind_is_judged_by_its_reason(self):
		self.assertEqual(sb.cause_of(v("Could not test", None, "No spec ran for this criterion.")), "agent_error")
		self.assertEqual(sb.cause_of(v("Could not test", None, "It cannot be tested here.")), "not_testable_here")


class TestBuild(unittest.TestCase):
	def setUp(self):
		self.out = sb.build([
			task("processa", W49, "item-1", [v("Pass"), v("Fail"), v("Could not test", "agent_failure", "No spec ran for this criterion.")]),
			task("processa", W49, "item-2", [v("Could not test", "agent_failure", "No spec ran for this criterion."),
				v("Could not test", "environment", "environment: no Employee row")]),
			task("processa", W50, "item-3", [v("Pass")]),
			task("one_fm", W49, "item-4", [v("Could not test", "agent_failure", "No spec ran for this criterion.")], instance="LOST"),
		], lost_instances={"LOST"})
		self.rows = {(r["repository"], r["week"]): r for r in self.out["rows"]}

	def test_groups_by_repository_and_week_with_totals_and_causes(self):
		self.assertEqual(set(self.rows), {("processa", "2026-W49"), ("processa", "2026-W50"), ("one_fm", "2026-W49")})
		r = self.rows[("processa", "2026-W49")]
		self.assertEqual((r["total"], r["pass"], r["fail"], r["could_not_test"]), (5, 1, 1, 3))
		self.assertEqual((r["agent_error"], r["environment"], r["real_failure"], r["passed"]), (2, 1, 1, 1))
		self.assertEqual(self.rows[("one_fm", "2026-W49")]["container_lost"], 1)

	def test_the_own_fault_share_counts_agent_error_and_container_lost(self):
		r = self.rows[("processa", "2026-W49")]
		self.assertEqual((r["could_not_test_own"], r["could_not_test_own_share"]), (2, round(2 / 3, 3)))
		self.assertEqual(self.out["could_not_test_own_share"], round(3 / 4, 3))  # 3 own of 4 could-not-test overall
		self.assertIsNone(self.rows[("processa", "2026-W50")]["could_not_test_own_share"])

	def test_common_reasons_are_ranked_and_carry_the_work_items(self):
		top = self.out["common_reasons"][0]
		self.assertEqual((top["cause"], top["count"]), ("agent_error", 2))
		self.assertEqual(top["work_items"], ["item-1", "item-2"])
		self.assertNotIn("passed", [r["cause"] for r in self.out["common_reasons"]])

	def test_empty_input_and_garbage_results_do_not_break_it(self):
		self.assertEqual(sb.build([], set())["rows"], [])
		bad = {"creation": W49, "instance": "", "request_payload": "not json", "result": "[1]"}
		self.assertEqual(sb.build([bad], set())["rows"], [])


class TestGetCauses(FrappeTestCase):
	def test_returns_the_six_causes_in_order_for_a_system_manager(self):
		frappe.set_user("Administrator")
		self.assertEqual(sb.get_causes(), ["passed", "real_failure", "environment", "not_testable_here", "agent_error", "container_lost"])

	def test_refuses_a_user_without_system_manager_with_403(self):
		frappe.set_user("Guest")
		frappe.flags.in_test = False  # only_for is a no-op while the test flag is set
		self.addCleanup(setattr, frappe.flags, "in_test", True)
		with self.assertRaises(frappe.PermissionError) as ctx:
			sb.get_causes()
		self.assertEqual(ctx.exception.http_status_code, 403)


if __name__ == "__main__":
	unittest.main()
