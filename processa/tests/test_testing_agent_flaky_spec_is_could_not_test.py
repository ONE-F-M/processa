"""A flaky spec is Could not test, never Pass: the patches applied to copies of the stored scripts, what each edited script decides, and
how the comment shows the two videos. Plain unittest: the scripts run against a stand-in for frappe."""

import json
import os
import unittest
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import patch

from processa.patches.v1_0 import prepare_pr_comment_passes_failed_try_video as comment_patch
from processa.patches.v1_0 import testing_agent_counts_a_flaky_spec_as_not_tested as verdict_patch
from processa.processa_connectors.operations import github as gh

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


VERDICT_LIVE = fixture("compute_verdict_live.py.txt")
VERDICT = verdict_patch.script(VERDICT_LIVE)
COMMENT_LIVE = fixture("prepare_pr_comment_live.py.txt")
COMMENT = comment_patch.script(COMMENT_LIVE)

CRITERIA = ["AC1 Given a, When b, Then c", "AC2 Given a, When b, Then c"]


class FakeFrappe:
	"""get_all answers by action with the stored result; any other action has no rows."""

	def __init__(self, runs):
		self.runs = runs

	def get_all(self, doctype, filters=None, **_kw):
		row = self.runs.get((filters or {}).get("action"))
		return [SimpleNamespace(result=json.dumps(row))] if row is not None else []

	@staticmethod
	def parse_json(text):
		return json.loads(text)


def spec(criterion, status):
	return {"criterion": criterion, "status": status, "file": f"{criterion}.spec.ts", "viewport": "desktop"}


def decide(script, head, base=None, criteria=CRITERIA):
	runs = {"run_specs": {"results": head}}
	if base is not None:
		runs["run_specs_on_base"] = {"results": base}
	result = {}
	env = {
		"instance": SimpleNamespace(name="i"),
		"frappe": FakeFrappe(runs),
		"task_data": {"criteria": criteria},
		"result": result,
	}
	exec(script, env)
	return result


def row(result, criterion):
	return next(v for v in result["verdict"] if v["criterion"].startswith(criterion))


class TestVerdict(unittest.TestCase):
	def test_the_patch_applies_and_compiles(self):
		self.assertIsNotNone(VERDICT)
		compile(VERDICT, "compute_verdict", "exec")

	def test_a_flaky_spec_is_could_not_test_and_the_run_is_not_a_pass(self):
		head = [spec("AC1", "flaky"), spec("AC2", "passed")]
		out = decide(VERDICT, head)
		flaky = row(out, "AC1")
		self.assertEqual(flaky["result"], "Could not test")
		self.assertEqual(flaky["reason"], "Failed once, passed on the rerun.")
		self.assertEqual(flaky["reason_kind"], "flaky")
		self.assertEqual(row(out, "AC2")["result"], "Pass")
		self.assertLess(out["criteria_passed"], out["criteria_total"])
		self.assertEqual(out["could_not_test_own"], 0)

	def test_the_stored_script_calls_the_same_run_a_pass(self):
		out = decide(VERDICT_LIVE, [spec("AC1", "flaky"), spec("AC2", "passed")])
		self.assertEqual(row(out, "AC1")["result"], "Pass")

	def test_every_spec_passing_on_the_first_try_is_a_pass_as_before(self):
		head = [spec("AC1", "passed"), spec("AC2", "passed")]
		out = decide(VERDICT, head)
		self.assertEqual(out["criteria_passed"], 2)
		self.assertEqual(out["verdict"], decide(VERDICT_LIVE, head)["verdict"])

	def test_a_failed_spec_next_to_a_flaky_one_is_still_a_fail(self):
		out = decide(VERDICT, [spec("AC1", "failed"), spec("AC2", "flaky")])
		self.assertEqual(row(out, "AC1")["result"], "Fail")
		self.assertEqual(row(out, "AC2")["result"], "Could not test")
		self.assertEqual(out["criteria_passed"], 0)

	def test_a_criterion_with_one_failed_and_one_flaky_spec_is_a_fail(self):
		out = decide(VERDICT, [spec("AC1", "flaky"), spec("AC1", "failed")], criteria=CRITERIA[:1])
		self.assertEqual(row(out, "AC1")["result"], "Fail")

	def test_a_spec_that_is_flaky_on_the_base_is_not_also_passing_on_the_base(self):
		head, base = [spec("AC1", "passed")], [spec("AC1", "flaky")]
		self.assertEqual(row(decide(VERDICT, head, base, CRITERIA[:1]), "AC1")["result"], "Pass")
		self.assertEqual(
			row(decide(VERDICT_LIVE, head, base, CRITERIA[:1]), "AC1")["result"], "Could not test"
		)

	def test_a_spec_that_passes_on_the_base_is_still_not_proof_of_the_change(self):
		out = decide(VERDICT, [spec("AC1", "passed")], [spec("AC1", "passed")], CRITERIA[:1])
		self.assertEqual(row(out, "AC1")["result"], "Could not test")

	def test_skipped_specs_still_read_as_skipped(self):
		out = decide(VERDICT, [spec("AC1", "skipped")], criteria=CRITERIA[:1])
		self.assertEqual(row(out, "AC1")["reason"], "All of its specs were skipped.")


class TestComment(unittest.TestCase):
	def run_script(self, script, uploads, verdict):
		result = {}
		runs = {"upload_videos": {"uploads": uploads}}
		env = {
			"instance": SimpleNamespace(name="i"),
			"frappe": FakeFrappe(runs),
			"task_data": {"verdict": verdict},
			"result": result,
		}
		exec(script, env)
		return json.loads(result["comment_verdict_json"]), result

	def test_the_patch_applies_and_compiles(self):
		self.assertIsNotNone(COMMENT)
		compile(COMMENT, "prepare_pr_comment", "exec")

	def test_both_links_reach_the_row_and_neither_overwrites_the_other(self):
		uploads = [
			{"criterion": "AC1", "url": "https://x/passed"},
			{"criterion": "AC1", "url": "https://x/failed", "attempt": "failed"},
		]
		rows, result = self.run_script(
			COMMENT, uploads, [{"criterion": "AC1 x", "result": "Could not test", "reason": "r"}]
		)
		self.assertEqual(rows[0]["video_url"], "https://x/passed")
		self.assertEqual(rows[0]["failed_video_url"], "https://x/failed")
		self.assertEqual(result["videos_linked"], 1)

	def test_a_run_without_a_failed_try_is_built_as_before(self):
		uploads = [{"criterion": "AC1", "url": "https://x/passed"}]
		verdict = [{"criterion": "AC1 x", "result": "Pass", "reason": "ok"}]
		self.assertEqual(
			self.run_script(COMMENT, uploads, verdict), self.run_script(COMMENT_LIVE, uploads, verdict)
		)

	def test_the_stored_script_lets_the_failed_try_overwrite_the_passed_one(self):
		uploads = [
			{"criterion": "AC1", "url": "https://x/passed"},
			{"criterion": "AC1", "url": "https://x/failed", "attempt": "failed"},
		]
		rows, _ = self.run_script(
			COMMENT_LIVE, uploads, [{"criterion": "AC1 x", "result": "Could not test", "reason": "r"}]
		)
		self.assertEqual(rows[0]["video_url"], "https://x/failed")


class TestRender(unittest.TestCase):
	FLAKY: ClassVar[dict] = {
		"criterion": "AC1 Given a, When b, Then c",
		"result": "Could not test",
		"evidence": "Failed once, passed on the rerun.",
		"reason_kind": "flaky",
		"video_url": "https://x/passed",
		"failed_video_url": "https://x/failed",
	}

	def test_the_row_says_flaky_and_links_both_videos(self):
		body = gh.render_comment("", "", [self.FLAKY])
		self.assertIn("flaky", body)
		self.assertIn("Failed try: https://x/failed", body)
		self.assertIn("Passed try: https://x/passed", body)

	def test_a_row_with_one_video_is_drawn_as_before(self):
		body = gh.render_comment("", "", [{**self.FLAKY, "failed_video_url": None, "reason_kind": None}])
		self.assertIn("**Video**\n\nhttps://x/passed", body)
		self.assertNotIn("Failed try", body)


class TestPatch(unittest.TestCase):
	def run_patch(self, module, stored):
		with patch.object(module, "frappe") as frappe:
			frappe.db.get_value.return_value = stored
			module.execute()
		return frappe.db

	def test_each_stores_its_patched_script(self):
		self.run_patch(verdict_patch, VERDICT_LIVE).set_value.assert_called_once_with(
			"Server Script", verdict_patch.NAME, "script", VERDICT
		)
		self.run_patch(comment_patch, COMMENT_LIVE).set_value.assert_called_once_with(
			"Server Script", comment_patch.NAME, "script", COMMENT
		)

	def test_running_twice_or_on_a_missing_or_hand_edited_script_changes_nothing(self):
		for module, patched, live in (
			(verdict_patch, VERDICT, VERDICT_LIVE),
			(comment_patch, COMMENT, COMMENT_LIVE),
		):
			edited = live.replace(module.EDITS[0][0], "# edited\n")
			for stored in (patched, None, edited):
				self.run_patch(module, stored).set_value.assert_not_called()


if __name__ == "__main__":
	unittest.main()

# Run by the Testing Agent acceptance suite.
