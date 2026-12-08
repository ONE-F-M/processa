"""diff_only criteria go on to the agent: the Measure the PR and Compute Verdict edits and the prompt step, on the stored texts as they are."""

import os
import re
import unittest

from processa.patches.v1_0 import testing_agent_checks_criteria_about_the_diff as patch

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def fixture(name):
	with open(os.path.join(FIXTURES, name)) as fh:
		return fh.read()


MEASURE = fixture("measure_with_labels.py.txt")
VERDICT = fixture("verdict_with_labels.py.txt")


class TestMeasure(unittest.TestCase):
	def test_the_edited_script_compiles_and_tells_the_agent_to_read_the_diff(self):
		new = patch.measure(MEASURE)
		compile(new, "measure", "exec")
		self.assertIn('_diff_only_ids = [t["id"] for t in _tri if t["label"] == "diff_only"]', new)
		self.assertIn("h.diff()", new)

	def test_a_diff_only_criterion_is_no_longer_skipped(self):
		skip = re.search(r"_skip = \[.*\]", patch.measure(MEASURE)).group(0)
		self.assertIn('"diff_only"', skip)

	def test_it_is_applied_once_and_after_the_needs_model_edit_too(self):
		from processa.patches.v1_0 import testing_agent_tests_criteria_that_need_a_model as model_patch

		new = patch.measure(MEASURE)
		self.assertIsNone(patch.measure(new))
		both = patch.measure(model_patch.measure(MEASURE))
		compile(both, "measure", "exec")
		self.assertIn('("ui", "api", "needs_model", "diff_only")', both)
		self.assertIn("_needs_model_ids", both)
		self.assertIn("_diff_only_ids", both)


class TestVerdict(unittest.TestCase):
	def test_a_diff_only_criterion_is_decided_from_the_spec(self):
		new = patch.verdict(VERDICT)
		compile(new, "verdict", "exec")
		self.assertIn('not in ("ui", "api", "diff_only")', new)
		self.assertIsNone(patch.verdict(new))


class TestPrompt(unittest.TestCase):
	PROMPT = f"5c. x {patch.OLD_CAN_NOT} y\n6. Tag a test @ui"

	def test_the_step_goes_in_once_and_the_diff_only_check_is_no_longer_called_untestable(self):
		new = patch.prompt(self.PROMPT)
		self.assertTrue(new.index("5h.") < new.index("6. Tag a test"))
		self.assertNotIn("a diff-only check", new)
		self.assertIsNone(patch.prompt(new))

	def test_a_prompt_with_no_step_6_is_left_alone(self):
		self.assertIsNone(patch.prompt("nothing"))
		self.assertIsNone(patch.prompt(""))

	def test_a_prompt_without_the_untestable_list_still_gets_the_step(self):
		self.assertIn("5h.", patch.prompt("5c. other\n6. Tag a test @ui"))


if __name__ == "__main__":
	unittest.main()
