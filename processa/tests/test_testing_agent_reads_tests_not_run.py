"""Measure the PR reads the coding agent's tests_not_run row as none matched. Plain unittest: the script runs against a stand-in for frappe."""

import unittest

from processa.patches.v1_0 import testing_agent_reads_tests_not_run as patch_
from processa.patches.v1_0 import testing_agent_reports_the_coding_agents_unit_tests as block_patch
from processa.tests import test_testing_agent_reports_the_coding_agents_unit_tests as base

NOT_RUN_MESSAGE = "No test file matches the changed files, so no tests ran."


def measure_with(script_block, runs):
	"""The coding_agent_unit that a Measure the PR block writes for the given run_tests row."""
	original = block_patch.MEASURE_BLOCK
	block_patch.MEASURE_BLOCK = script_block
	try:
		return base.measure(runs)["coding_agent_unit"]
	finally:
		block_patch.MEASURE_BLOCK = original


class TestMeasureThePrReadsTestsNotRun(unittest.TestCase):
	def setUp(self):
		self.old = block_patch.MEASURE_BLOCK
		self.new = patch_.measure(self.old)
		self.row = {"run_tests": base.coding_run("tests_not_run", modules=(), out=NOT_RUN_MESSAGE)}

	def test_the_block_before_the_patch_cannot_read_a_tests_not_run_row(self):
		self.assertEqual(measure_with(self.old, self.row)["state"], "unknown")

	def test_a_tests_not_run_row_is_none_matched(self):
		unit = measure_with(self.new, self.row)
		self.assertEqual(unit["state"], "none_matched")
		self.assertEqual(unit["line"], "Unit tests: none matched the changed files")
		self.assertFalse(unit["reuse"])

	def test_a_row_with_no_readable_status_is_still_unknown(self):
		self.assertEqual(measure_with(self.new, {"run_tests": base.coding_run("garbage")})["state"], "unknown")

	def test_passed_and_failed_rows_read_as_before(self):
		self.assertEqual(measure_with(self.new, {"run_tests": base.coding_run()})["state"], "passed")
		failed = {"run_tests": base.coding_run("tests_failed", failing=["test_a (processa.tests.test_x.T)"])}
		self.assertEqual(measure_with(self.new, failed)["state"], "failed")

	def test_an_older_passed_row_with_the_no_tests_text_is_still_none_matched(self):
		row = {"run_tests": base.coding_run(modules=(), out=NOT_RUN_MESSAGE)}
		self.assertEqual(measure_with(self.new, row)["state"], "none_matched")


class TestThePatch(unittest.TestCase):
	def test_it_changes_the_script_once_and_leaves_a_changed_one_alone(self):
		new = patch_.measure(block_patch.MEASURE_BLOCK)
		self.assertIsNotNone(new)
		compile(new, "script", "exec")
		self.assertIsNone(patch_.measure(new))
		self.assertIsNone(patch_.measure(""))
		self.assertIsNone(patch_.measure(None))
		self.assertIsNone(patch_.measure("edited by hand"))

# Run by the Testing Agent acceptance suite.
