"""A criterion about server-side behaviour is labelled api, not ui. Plain unittest: no site."""

import re
import unittest

from processa.patches.v1_0 import testing_agent_labels_server_side_criteria_api as n
from processa.patches.v1_0 import testing_agent_triages_criteria_first as p

BEFORE = p.MEASURE_BLOCK
AFTER = n.patched(BEFORE)

SERVER_SIDE = [
	"AC1 Submitting without a reason throws a validation error",
	"AC2 The controller rejects a code that does not start with a plus sign",
	"AC3 The scheduled job sets the status on every old record",
	"AC4 The migration backfills the missing field",
	"AC5 A before-save hook refuses a negative amount",
	"AC6 The database holds one row per employee after the update",
]


def labels(block, criteria):
	"""Run the stored block the way the script runs it; returns {id: label}."""
	result = {}
	exec(block, {"re": re, "task_data": {"criteria": criteria, "instruction": "I."}, "result": result})
	return {t["id"]: t["label"] for t in result["criteria_triage"]}


class TestServerSideCriteria(unittest.TestCase):
	def test_the_patch_applies_once_and_does_nothing_twice(self):
		self.assertIsNotNone(AFTER)
		compile(AFTER, "measure", "exec")
		self.assertIsNone(n.patched(AFTER))

	def test_the_patch_does_nothing_when_the_line_is_missing_or_edited(self):
		self.assertIsNone(n.patched(""))
		self.assertIsNone(n.patched("_API = re.compile(r'x')\n"))

	def test_before_the_patch_server_side_criteria_went_to_the_browser(self):
		self.assertEqual(set(labels(BEFORE, SERVER_SIDE).values()), {"ui"})

	def test_after_the_patch_they_are_api(self):
		self.assertEqual(set(labels(AFTER, SERVER_SIDE).values()), {"api"})

	def test_a_screen_word_keeps_the_criterion_ui(self):
		out = labels(AFTER, ["AC1 Saving the form shows a validation error", "AC2 The dialog says the hook refused the change"])
		self.assertEqual(set(out.values()), {"ui"})

	def test_the_earlier_rules_still_win(self):
		out = labels(
			AFTER,
			[
				"AC1 A test covers the validation",  # unit_test
				"AC2 The diff adds a controller",  # diff_only
				"AC3 Payroll validation is correct with real payroll data in production",  # production_only
				"AC4 The push notification hook fires on the Android app",  # native_device
			],
		)
		self.assertEqual(out, {"AC1": "unit_test", "AC2": "diff_only", "AC3": "production_only", "AC4": "native_device"})

	def test_the_old_api_words_and_the_default_are_unchanged(self):
		out = labels(AFTER, ["AC1 The endpoint returns JSON", "AC2 Something vague", "AC3 The page opens"])
		self.assertEqual(out, {"AC1": "api", "AC2": "ui", "AC3": "ui"})

	def test_a_patch_that_backfills_is_still_diff_only(self):
		# "the patch" is a diff_only word that comes first: unchanged here, noted in the pull request.
		self.assertEqual(labels(AFTER, ["AC1 The patch backfills field X"]), {"AC1": "diff_only"})
