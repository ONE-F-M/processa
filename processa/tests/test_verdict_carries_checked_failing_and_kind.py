# Copyright (c) 2026, one-fm and contributors
"""Compute Verdict's entries carry what was checked, the failing assertion and why a criterion could not be tested, and the verdict is untouched."""

import unittest
from unittest.mock import patch

from processa.patches.v1_0 import verdict_carries_checked_failing_and_kind as p
from processa.patches.v1_0 import verdict_evidence_names_the_assertion as earlier
from processa.tests.test_verdict_evidence_names_the_assertion import (
	PRODUCTION,
	passed,
	run,
	spec,
)

# The production script after the earlier patch, which adds "_asserted", then this patch.
EARLIER = PRODUCTION.replace(earlier.ANCHOR_FIND, earlier.FIND + earlier.ANCHOR_FIND).replace(
	earlier.ANCHOR_PASS, earlier.ANCHOR_PASS + earlier.PASS
)
PATCHED = p.patched(EARLIER)
CRITERIA = ["AC1 | Given a | Then b", "AC2 | Given c | Then d", "AC3 | Given e | Then f"]


def entry(out, n):
	return out["verdict"][n - 1]


class TestFields(unittest.TestCase):
	def test_the_patch_applies_to_the_script_that_has_the_earlier_patch(self):
		self.assertIsNotNone(PATCHED)
		compile(PATCHED, "compute_verdict", "exec")

	def test_a_pass_lists_what_its_specs_asserted_tags_included(self):
		out = run(
			PATCHED,
			CRITERIA[:1],
			[passed("AC1")],
			specs=[
				spec("ac1.spec.js", "AC1: title is shown (UI)", "AC1: three rows come back (server, REST)")
			],
		)
		self.assertEqual(
			entry(out, 1)["checked"], ["title is shown (UI)", "three rows come back (server, REST)"]
		)
		self.assertNotIn("failing_assertion", entry(out, 1))
		self.assertNotIn("reason_kind", entry(out, 1))

	def test_a_fail_carries_the_failing_assertion_with_expected_and_received(self):
		text = "expect(locator).toHaveText(expected)\n\nExpected: 'Leave'\nReceived: 'Leaves'"
		out = run(
			PATCHED,
			CRITERIA[:1],
			[{"criterion": "AC1", "status": "failed", "failing_assertion": text}],
			specs=[spec("ac1.spec.js", "AC1: title is Leave (UI)")],
		)
		self.assertEqual(entry(out, 1)["result"], "Fail")
		self.assertEqual(entry(out, 1)["failing_assertion"], text)
		self.assertEqual(entry(out, 1)["reason"], text)  # the reason is as before

	def test_a_fail_with_no_assertion_text_adds_no_failing_assertion(self):
		out = run(PATCHED, CRITERIA[:1], [{"criterion": "AC1", "status": "failed"}])
		self.assertEqual(entry(out, 1)["reason"], "A spec failed on the PR head.")
		self.assertNotIn("failing_assertion", entry(out, 1))

	def test_a_criterion_a_spec_reported_it_cannot_run_is_not_testable(self):
		out = run(
			PATCHED,
			CRITERIA[:1],
			[{"criterion": "AC1", "status": "could_not_test", "reason": "native_device"}],
		)
		self.assertEqual(entry(out, 1)["reason_kind"], "not_testable")
		self.assertEqual(entry(out, 1)["reason"], "native_device")

	def test_no_spec_all_skipped_and_a_spec_that_also_passes_on_the_base_are_agent_failures(self):
		out = run(
			PATCHED,
			CRITERIA,
			[{"criterion": "AC2", "status": "skipped"}, passed("AC3")],
			[passed("AC3")],
		)
		self.assertEqual([v["result"] for v in out["verdict"]], ["Could not test"] * 3)
		self.assertEqual([v["reason_kind"] for v in out["verdict"]], ["agent_failure"] * 3)

	def test_no_more_than_ten_assertions_of_200_characters_are_listed(self):
		lines = [f"AC1: check {i} " + "x" * 300 + " (UI)" for i in range(15)]
		out = run(PATCHED, CRITERIA[:1], [passed("AC1")], specs=[spec("ac1.spec.js", *lines)])
		checked = entry(out, 1)["checked"]
		self.assertEqual(len(checked), 10)
		self.assertTrue(all(len(c) <= 200 for c in checked))

	def test_a_criterion_with_no_assertion_line_has_no_checked_field(self):
		out = run(PATCHED, CRITERIA[:1], [passed("AC1")])
		self.assertNotIn("checked", entry(out, 1))

	def test_the_verdict_counts_and_reasons_are_the_same_with_and_without_the_patch(self):
		head = [
			passed("AC1"),
			{"criterion": "AC2", "status": "failed", "failing_assertion": "boom"},
			{"criterion": "AC3", "status": "could_not_test", "reason": "native_device"},
		]
		specs = [spec("a.spec.js", "AC1: a (UI)", "AC2: b (UI)")]
		before = run(EARLIER, CRITERIA, head, specs=specs)
		after = run(PATCHED, CRITERIA, head, specs=specs)
		for key in ("criteria_passed", "criteria_total", "could_not_test_own", "escalate"):
			self.assertEqual(before[key], after[key])
		self.assertEqual(
			[(v["criterion"], v["result"], v["reason"]) for v in before["verdict"]],
			[(v["criterion"], v["result"], v["reason"]) for v in after["verdict"]],
		)


class TestPatch(unittest.TestCase):
	def run_patch(self, stored):
		with patch.object(p, "frappe") as frappe:
			frappe.db.get_value.return_value = stored
			p.execute()
		return frappe.db

	def test_it_stores_the_patched_script(self):
		db = self.run_patch(EARLIER)
		db.set_value.assert_called_once_with("Server Script", p.NAME, "script", PATCHED)

	def test_running_it_twice_changes_nothing_the_second_time(self):
		self.run_patch(PATCHED).set_value.assert_not_called()

	def test_a_script_without_the_earlier_patch_or_a_site_without_the_script_is_left_alone(self):
		self.run_patch(PRODUCTION).set_value.assert_not_called()
		self.run_patch(None).set_value.assert_not_called()

	def test_a_script_that_was_edited_by_hand_is_left_alone(self):
		edited = EARLIER.replace("A spec failed on the PR head.", "A spec failed.")
		self.run_patch(edited).set_value.assert_not_called()


if __name__ == "__main__":
	unittest.main()
