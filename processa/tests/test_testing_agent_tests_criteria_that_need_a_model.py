"""needs_model criteria go on to the agent: the Measure the PR and Compute Verdict edits, applied to the stored texts as they are."""

import os
import re
import unittest

from processa.agents_sandbox.sandbox import triage_edit
from processa.patches.v1_0 import testing_agent_tests_criteria_that_need_a_model as patch

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def fixture(name):
	with open(os.path.join(FIXTURES, name)) as fh:
		return fh.read()


MEASURE = fixture("measure_with_labels.py.txt")
VERDICT = fixture("verdict_with_labels.py.txt")


class TestAllowLabel(unittest.TestCase):
	def test_every_tuple_of_labels_that_go_on_gets_the_label_once(self):
		new = triage_edit.allow_label(MEASURE, "needs_model")
		self.assertNotIn('("ui", "api")', new)
		self.assertEqual(new.count('("ui", "api", "needs_model")'), MEASURE.count('("ui", "api")'))
		self.assertIsNone(triage_edit.allow_label(new, "needs_model"))

	def test_a_tuple_that_already_has_another_label_keeps_it(self):
		new = triage_edit.allow_label('x in ("ui", "api", "unit_test")', "needs_model")
		self.assertEqual(new, 'x in ("ui", "api", "unit_test", "needs_model")')

	def test_text_without_the_tuple_or_empty_is_left_alone(self):
		self.assertIsNone(triage_edit.allow_label("nothing here", "needs_model"))
		self.assertIsNone(triage_edit.allow_label("", "needs_model"))


class TestMeasure(unittest.TestCase):
	def test_the_edited_script_still_compiles_and_names_the_criteria_with_the_note(self):
		new = patch.measure(MEASURE)
		compile(new, "measure", "exec")
		self.assertIn('_needs_model_ids = [t["id"] for t in _tri if t["label"] == "needs_model"]', new)
		self.assertIn("model_mode with mode live", new)

	def test_a_needs_model_criterion_is_no_longer_skipped(self):
		new = patch.measure(MEASURE)
		skip = re.search(r"_skip = \[.*\]", new).group(0)
		self.assertIn('"needs_model"', skip)

	def test_it_is_applied_once(self):
		self.assertIsNone(patch.measure(patch.measure(MEASURE)))

	def test_a_script_without_the_instruction_line_is_left_alone(self):
		self.assertIsNone(patch.measure(MEASURE.replace('for t in _skip) + "."\n', 'for t in _skip)\n')))


class TestVerdict(unittest.TestCase):
	def test_a_needs_model_criterion_is_decided_from_the_spec_like_ui_and_api(self):
		new = patch.verdict(VERDICT)
		compile(new, "verdict", "exec")
		self.assertIn('not in ("ui", "api", "needs_model")', new)
		self.assertIsNone(patch.verdict(new))


class TestPrompt(unittest.TestCase):
	PROMPT = f"5b. x. {patch.OLD_SENTENCE}\n6. Tag a test @ui"

	def test_the_skip_everything_sentence_is_replaced_once(self):
		new = patch.prompt(self.PROMPT)
		self.assertNotIn(patch.OLD_SENTENCE, new)
		self.assertIn("model_mode live", new)
		self.assertIsNone(patch.prompt(new))

	def test_a_prompt_edited_by_hand_is_left_alone(self):
		self.assertIsNone(patch.prompt("5b. something else\n6. Tag a test @ui"))
		self.assertIsNone(patch.prompt(""))


if __name__ == "__main__":
	unittest.main()
