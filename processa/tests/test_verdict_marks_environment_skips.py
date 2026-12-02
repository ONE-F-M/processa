"""A spec that skipped for missing data is an environment problem in the verdict; nothing else changes."""

import unittest
from unittest.mock import patch

from processa.patches.v1_0 import verdict_marks_environment_skips as p
from processa.tests.test_verdict_carries_checked_failing_and_kind import CRITERIA, run
from processa.tests.test_verdict_carries_checked_failing_and_kind import PATCHED as BEFORE

AFTER = p.patched(BEFORE)
REASON = "environment: no Employee with a Leave Allocation"


def entry(out, n):
	return out["verdict"][n - 1]


class TestEnvironment(unittest.TestCase):
	def test_the_patch_applies_to_the_script_the_earlier_patch_left_and_compiles(self):
		self.assertIsNotNone(AFTER)
		compile(AFTER, "compute_verdict", "exec")

	def test_before_the_patch_a_missing_data_skip_was_not_testable(self):
		out = run(BEFORE, CRITERIA[:1], [{"criterion": "AC1", "status": "could_not_test", "reason": REASON}])
		self.assertEqual(entry(out, 1)["reason_kind"], "not_testable")

	def test_a_spec_that_skipped_for_missing_data_is_environment_and_keeps_its_reason(self):
		out = run(AFTER, CRITERIA[:1], [{"criterion": "AC1", "status": "could_not_test", "reason": REASON}])
		self.assertEqual(entry(out, 1)["result"], "Could not test")
		self.assertEqual(entry(out, 1)["reason_kind"], "environment")
		self.assertEqual(entry(out, 1)["reason"], REASON)

	def test_the_marker_is_not_case_sensitive(self):
		out = run(AFTER, CRITERIA[:1], [{"criterion": "AC1", "status": "could_not_test", "reason": "  Environment: x"}])
		self.assertEqual(entry(out, 1)["reason_kind"], "environment")

	def test_native_device_stays_not_testable_and_a_failure_is_never_environment(self):
		out = run(
			AFTER,
			CRITERIA[:2],
			[
				{"criterion": "AC1", "status": "could_not_test", "reason": "native_device"},
				{"criterion": "AC2", "status": "failed", "failing_assertion": "environment: not found"},
			],
		)
		self.assertEqual(entry(out, 1)["reason_kind"], "not_testable")
		self.assertEqual(entry(out, 2)["result"], "Fail")
		self.assertNotIn("reason_kind", entry(out, 2))

	def test_agent_failures_and_the_verdict_are_unchanged(self):
		head = [{"criterion": "AC2", "status": "skipped"}]
		before = run(BEFORE, CRITERIA, head)
		after = run(AFTER, CRITERIA, head)
		self.assertEqual(before, after)


class TestPatch(unittest.TestCase):
	def run_patch(self, stored):
		with patch.object(p, "frappe") as frappe:
			frappe.db.get_value.return_value = stored
			p.execute()
		return frappe.db

	def test_it_stores_the_patched_script(self):
		self.run_patch(BEFORE).set_value.assert_called_once_with("Server Script", p.NAME, "script", AFTER)

	def test_it_does_nothing_twice_without_the_earlier_patch_or_on_a_missing_script(self):
		self.run_patch(AFTER).set_value.assert_not_called()
		self.run_patch("verdict = []\n").set_value.assert_not_called()
		self.run_patch(None).set_value.assert_not_called()


if __name__ == "__main__":
	unittest.main()
