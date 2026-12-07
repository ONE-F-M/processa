"""A Work Item can set a criterion's label, and a criterion about a real model's answer is needs_model. Plain unittest: no site."""

import re
import unittest

from processa.patches.v1_0 import testing_agent_explicit_labels_and_needs_model as n
from processa.patches.v1_0 import testing_agent_labels_server_side_criteria_api as earlier
from processa.patches.v1_0 import testing_agent_triages_criteria_first as p

BEFORE = p.MEASURE_BLOCK
AFTER = n.patched(BEFORE)
BOTH = n.patched(earlier.patched(BEFORE))  # this change on top of the server-side words change


def run(block, criteria):
	"""Run the stored block the way the script runs it; returns the result dict."""
	result = {}
	exec(block, {"re": re, "task_data": {"criteria": criteria, "instruction": "I."}, "result": result})
	return result


def labels(block, criteria):
	return {t["id"]: t["label"] for t in run(block, criteria)["criteria_triage"]}


class TestPatch(unittest.TestCase):
	def test_it_applies_once_compiles_and_does_nothing_twice(self):
		self.assertIsNotNone(AFTER)
		compile(AFTER, "measure", "exec")
		self.assertIsNone(n.patched(AFTER))

	def test_it_does_nothing_when_a_line_is_missing(self):
		self.assertIsNone(n.patched(""))
		self.assertIsNone(n.patched(n.RULE_OLD))  # the second line is missing

	def test_it_works_on_top_of_the_server_side_words_change(self):
		self.assertIsNotNone(BOTH)
		self.assertEqual(labels(BOTH, ["AC1 A validation error is thrown", "AC2 [ui] The page opens"]), {"AC1": "api", "AC2": "ui"})


class TestExplicitLabels(unittest.TestCase):
	def test_an_explicit_label_beats_the_keywords(self):
		self.assertEqual(labels(BEFORE, ["AC1 A test covers the page"]), {"AC1": "unit_test"})
		self.assertEqual(labels(AFTER, ["AC1 [ui] A test covers the page"]), {"AC1": "ui"})

	def test_it_works_for_every_label_in_any_case(self):
		out = labels(AFTER, [f"AC{i} [{tag}] The page opens" for i, tag in enumerate(
			["ui", "API", "unit_test", "diff_only", "production_only", "native_device", "needs_model"], 1)])
		self.assertEqual(list(out.values()), ["ui", "api", "unit_test", "diff_only", "production_only", "native_device", "needs_model"])

	def test_an_explicit_label_that_is_not_testable_says_so(self):
		result = run(AFTER, ["AC1 [native_device] The page opens"])
		self.assertEqual(result["testable_count"], 0)
		self.assertEqual(result["criteria_triage"][0]["reason"], "Not tested: its Work Item says so (native_device).")

	def test_a_tag_that_is_not_a_label_is_ignored(self):
		self.assertEqual(labels(AFTER, ["AC1 [banana] A test covers the page"]), {"AC1": "unit_test"})

	def test_a_criterion_without_a_tag_is_unchanged(self):
		self.assertEqual(labels(AFTER, ["AC1 The page opens", "AC2 The endpoint returns JSON"]), {"AC1": "ui", "AC2": "api"})


class TestNeedsModel(unittest.TestCase):
	EXAMPLES = [
		"AC1 The answer quality is good",
		"AC2 The agent's reply is correct",
		"AC3 A real model answer names the leave balance",
	]

	def test_before_the_change_these_were_tried_as_ui(self):
		self.assertEqual(set(labels(BEFORE, self.EXAMPLES).values()), {"ui"})

	def test_after_the_change_they_are_needs_model_and_not_testable(self):
		result = run(AFTER, self.EXAMPLES)
		self.assertEqual({t["label"] for t in result["criteria_triage"]}, {"needs_model"})
		self.assertEqual(result["testable_count"], 0)
		self.assertIn("cover answer quality", result["criteria_triage"][0]["reason"])
		self.assertIn("write no spec", run(AFTER, self.EXAMPLES + ["AC4 The page opens"])["instruction"])

	def test_the_earlier_rules_still_win(self):
		self.assertEqual(labels(AFTER, ["AC1 A test covers the answer quality"]), {"AC1": "unit_test"})
		self.assertEqual(labels(AFTER, ["AC1 The push notification shows the model reply is correct"]), {"AC1": "native_device"})

	def test_a_screen_about_the_model_is_not_needs_model(self):
		self.assertEqual(labels(AFTER, ["AC1 The AI Model list shows the baseline model"]), {"AC1": "ui"})
