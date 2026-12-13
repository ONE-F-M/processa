"""The report's unit-test line and the reuse of the coding agent's run_tests row: the patch applied to copies of the stored scripts, and what
each edited script decides. Plain unittest: the scripts run against a stand-in for frappe."""

import json
import os
import re
import unittest
from types import SimpleNamespace

from processa.patches.v1_0 import testing_agent_reports_the_coding_agents_unit_tests as patch_
from processa.patches.v1_0 import testing_agent_runs_the_prs_unit_tests as unit_patch
from processa.patches.v1_0.testing_agent_verdict_counts_testable_criteria import COMMENT_TEXT_NEW
from processa.tests.test_prepare_pr_comment_passes_verdict_fields import STAGING as PREPARE_STAGING

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")
HEAD = "a" * 40


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


class FakeFrappe:
	"""get_all answers by action: runs is {action: result dict}; broken makes every read raise, as an unreadable table would."""

	def __init__(self, runs, broken=False):
		self.runs, self.broken, self.asked = runs, broken, []

	def get_all(self, doctype, filters=None, fields=None, **_kw):
		if self.broken:
			raise RuntimeError("the run records could not be read")
		self.asked.append(dict(filters or {}))
		row = self.runs.get((filters or {}).get("action"))
		if doctype == "Agent Sandbox Run" and row is not None:
			return [SimpleNamespace(result=row if isinstance(row, str) else json.dumps(row), state="completed", creation=0)]
		return []

	@staticmethod
	def parse_json(text):
		return json.loads(text)


def coding_run(status="tests_passed", modules=("processa.tests.test_x",), failing=(), out=None):
	header = "Test modules run: " + ", ".join(modules) + "\n" if modules else ""
	return {"status": status, "failing_tests": list(failing), "commit": HEAD, "stdout_tail": header + (out if out is not None else "Ran 3 tests\nOK\n")}


def measure(runs, paths=("processa/api/x.py", "processa/tests/test_x.py"), broken=False, instruction=None, work_item="item-a", head=HEAD):
	"""What the appended block of Measure the PR writes, for a coding agent's run_tests row (or none)."""
	frappe = FakeFrappe(runs, broken)
	text = instruction if instruction is not None else "Test it.\n\nChecked by the pull request's own unit tests, not by a spec: AC1. Write no spec for them; after prepare_site and checkout_pr_head, call run_pr_tests once."
	scope = {"re": re, "frappe": frappe, "paths": list(paths), "result": {"head_sha": head, "instruction": text}, "task_data": {"work_item": work_item}}
	exec(patch_.MEASURE_BLOCK, scope)
	scope["result"]["_asked"] = frappe.asked
	return scope["result"]


class TestTheLine(unittest.TestCase):
	def line(self, **kw):
		return measure(**kw)["coding_agent_unit"]["line"]

	def test_a_passing_run_on_this_commit(self):
		self.assertEqual(self.line(runs={"run_tests": coding_run()}), "Unit tests: passed, run by the coding agent on this commit")

	def test_a_failed_run_names_its_first_failing_test(self):
		runs = {"run_tests": coding_run("tests_failed", failing=["test_a (processa.tests.test_x.T)", "test_b (processa.tests.test_x.T)"])}
		self.assertEqual(self.line(runs=runs), "Unit tests: failed, run by the coding agent on this commit: test_a (processa.tests.test_x.T)")

	def test_a_run_where_no_test_file_matched(self):
		runs = {"run_tests": coding_run(modules=(), out="No test file matches the changed files, so no tests ran.")}
		out = measure(runs)
		self.assertEqual(out["coding_agent_unit"]["line"], "Unit tests: none matched the changed files")
		self.assertEqual(out["coding_agent_unit"]["state"], "none_matched")
		self.assertFalse(out["coding_agent_unit"]["reuse"])  # nothing to decide a criterion from

	def test_no_row_on_the_pr_head_is_not_run_by_the_coding_agent(self):
		out = measure({})
		self.assertEqual(out["coding_agent_unit"]["line"], "Unit tests: not run by the coding agent for this commit")
		self.assertEqual(out["_asked"], [{"work_item": "item-a", "action": "run_tests", "commit_sha": HEAD}])  # looked up by the PR head
		self.assertEqual(measure({}, work_item="")["coding_agent_unit"]["state"], "not_run")

	def test_records_that_cannot_be_read_are_unknown_and_the_run_goes_on(self):
		for kw in ({"broken": True}, {"runs": {"run_tests": "not json {"}}, {"runs": {"run_tests": {"status": "weird"}}}):
			out = measure(**{"runs": {}, **kw})
			self.assertEqual(out["coding_agent_unit"]["line"], "Unit tests: unknown, the run records could not be read", kw)
			self.assertFalse(out["coding_agent_unit"]["reuse"], kw)
			self.assertIn("run_pr_tests once", out["instruction"], kw)  # it falls back to run_pr_tests
			self.assertEqual(out["tests_changed"], ["processa/tests/test_x.py"], kw)  # and still wrote the rest


class TestWhenARowMayBeReused(unittest.TestCase):
	def reuse(self, run=None, paths=("processa/api/x.py", "processa/tests/test_x.py")):
		return measure({"run_tests": run or coding_run()}, paths=paths)["coding_agent_unit"]["reuse"]

	def test_a_passing_or_failing_run_that_covers_the_prs_tests_is_reused(self):
		self.assertTrue(self.reuse())
		self.assertTrue(self.reuse(coding_run("tests_failed", failing=["test_a (x)"])))

	def test_the_instruction_stops_asking_for_run_pr_tests_only_when_reused(self):
		out = measure({"run_tests": coding_run()})
		self.assertIn("do not call run_pr_tests", out["instruction"])
		self.assertNotIn("call run_pr_tests once", out["instruction"])
		self.assertIn("AC1", out["instruction"])
		self.assertIn("call run_pr_tests once", measure({"run_tests": coding_run(modules=())})["instruction"])
		self.assertEqual(measure({"run_tests": coding_run()}, instruction="")["instruction"], "")  # no unit_test criterion: nothing to say

	def test_a_run_that_also_ran_node_tests_or_picked_something_else_is_not_reused(self):
		self.assertFalse(self.reuse(coding_run(modules=("processa.tests.test_x", "src/lib/a.test.mjs"))))
		self.assertFalse(self.reuse(coding_run(modules=("processa.tests.test_x", "processa.other.test_y"))))  # a module run_pr_tests would not pick

	def test_a_run_that_skipped_a_test_the_pr_changed_is_not_reused(self):
		paths = ("processa/api/x.py", "processa/tests/test_x.py", "processa/tests/test_z.py")
		self.assertFalse(self.reuse(paths=paths))  # test_z was changed by the PR and not run
		self.assertTrue(self.reuse(coding_run(modules=("processa.tests.test_x", "processa.tests.test_z")), paths=paths))

	def test_a_run_with_no_module_header_is_not_reused(self):
		self.assertFalse(self.reuse(coding_run(modules=())))

	def test_the_test_files_the_pr_changed_come_from_its_own_file_list(self):
		out = measure({}, paths=("a/test_a.py", "a/b.py", "web/x.test.mjs", "web/x.test.ts", "docs/testing.md"))
		self.assertEqual(out["tests_changed"], ["a/test_a.py", "web/x.test.mjs", "web/x.test.ts"])


UNIT = [{"id": "AC1", "label": "unit_test", "reason": ""}]
UI = [{"id": "AC1", "label": "ui", "reason": ""}]


def verdict_script():
	return patch_.verdict(unit_patch.verdict(fixture("compute_verdict.py.txt")))


def run_verdict(criteria, triage, runs, coding=None, tests_changed=("processa/tests/test_x.py",), script=None):
	task_data = {"criteria": criteria, "criteria_triage": triage, "review_tier": "sonnet", "tests_changed": list(tests_changed)}
	if coding is not None:
		task_data["coding_agent_unit"] = coding
	scope = {"frappe": FakeFrappe(runs), "instance": SimpleNamespace(name="i1"), "result": {}, "task_data": task_data}
	exec(script or verdict_script(), scope)
	return scope["result"]


def reusable(state="passed", first_failing=""):
	return {"state": state, "reuse": True, "first_failing": first_failing, "modules": ["processa.tests.test_x"],
		"line": "Unit tests: " + state + ", run by the coding agent on this commit"}


class TestVerdict(unittest.TestCase):
	def entry(self, runs, coding, **kw):
		return run_verdict(["AC1 A unit test covers it"], UNIT, runs, coding, **kw)["verdict"][0]

	def test_a_passing_coding_agent_run_is_a_pass_when_the_pr_changes_a_test(self):
		entry = self.entry({}, reusable())
		self.assertEqual(entry["result"], "Pass")
		self.assertIn("decided from the coding agent's unit-test run on this commit", entry["reason"])
		self.assertEqual(entry["decided_from"], "coding_agent_run")

	def test_a_failing_coding_agent_run_is_a_fail_with_the_test_name(self):
		entry = self.entry({}, reusable("failed", "test_a (processa.tests.test_x.T)"))
		self.assertEqual(entry["result"], "Fail")
		self.assertIn("test_a (processa.tests.test_x.T)", entry["reason"])
		self.assertIn("coding agent's unit-test run", entry["reason"])

	def test_passing_tests_the_pr_did_not_touch_do_not_prove_the_criterion_here_either(self):
		entry = self.entry({}, reusable(), tests_changed=())
		self.assertEqual((entry["result"], entry["reason_kind"]), ("Could not test", "not_testable"))
		self.assertIn("adds or changes none", entry["reason"])

	def test_without_a_reusable_row_it_decides_as_before_from_run_pr_tests_or_not_at_all(self):
		none = self.entry({}, {"state": "not_run", "reuse": False, "line": "x"})
		self.assertEqual((none["result"], none["reason_kind"]), ("Could not test", "agent_failure"))  # tests were not run
		own = self.entry({"run_pr_tests": {"outcome": "passed", "modules": ["a"], "tests_changed": ["a/tests/test_a.py"]}}, {"state": "not_run", "reuse": False, "line": "x"})
		self.assertEqual(own["result"], "Pass")
		self.assertNotIn("coding agent", own["reason"])
		self.assertNotIn("decided_from", own)

	def test_a_passing_row_that_may_not_be_reused_decides_nothing(self):
		for state in ("passed", "failed"):
			coding = {**reusable(state, "test_a (x)"), "reuse": False}  # e.g. the coding agent also ran node tests
			entry = self.entry({}, coding)
			self.assertEqual((entry["result"], entry["reason_kind"]), ("Could not test", "agent_failure"), state)
			self.assertNotIn("decided_from", entry)

	def test_run_pr_tests_wins_when_both_exist(self):
		entry = self.entry({"run_pr_tests": {"outcome": "failed", "failing": ["test_q (a)"], "modules": ["a"], "tests_changed": []}}, reusable())
		self.assertEqual(entry["result"], "Fail")
		self.assertIn("test_q (a)", entry["reason"])
		self.assertNotIn("decided_from", entry)

	def test_a_ui_criterion_is_not_touched_by_the_coding_agents_run(self):
		out = run_verdict(["AC1 Opens a page"], UI, {}, reusable())
		self.assertEqual(out["verdict"][0]["reason_kind"], "agent_failure")  # no spec ran
		self.assertNotIn("decided_from", out["verdict"][0])


class TestTheLineInTheVerdict(unittest.TestCase):
	def line(self, runs, coding, triage=UNIT, criteria=("AC1 A unit test covers it",)):
		return run_verdict(list(criteria), triage, runs, coding)["unit_tests_line"]

	def test_the_coding_agents_line_is_kept_when_run_pr_tests_did_not_run(self):
		for coding in (reusable(), reusable("failed", "test_a (x)"), {"state": "not_run", "reuse": False, "line": "Unit tests: not run by the coding agent for this commit"},
				{"state": "none_matched", "reuse": False, "line": "Unit tests: none matched the changed files"}):
			self.assertEqual(self.line({}, coding), coding["line"])

	def test_without_a_unit_test_criterion_the_line_is_still_the_coding_agents(self):
		self.assertEqual(self.line({}, reusable(), UI, ("AC1 Opens a page",)), "Unit tests: passed, run by the coding agent on this commit")

	def test_a_run_pr_tests_run_is_reported_as_the_testing_agents(self):
		for outcome, text in (("passed", "Unit tests: passed, run by the Testing Agent on this commit"), ("failed", "Unit tests: failed, run by the Testing Agent on this commit"),
				("no_tests", "Unit tests: none matched the changed files")):
			run = {"outcome": outcome, "failing": ["t (a)"], "modules": ["a"], "tests_changed": []}
			self.assertEqual(self.line({"run_pr_tests": run}, {"state": "not_run", "reuse": False, "line": "x"}), text)

	def test_no_measure_output_gives_unknown(self):
		self.assertEqual(self.line({}, None), "Unit tests: unknown, the run records could not be read")

	def test_the_line_alone_never_changes_a_verdict(self):
		for coding in (None, reusable("failed", "t (a)"), {"state": "unknown", "reuse": False, "line": "Unit tests: unknown, the run records could not be read"}):
			out = run_verdict(["AC1 Opens a page"], UI, {}, coding)
			base = run_verdict(["AC1 Opens a page"], UI, {}, None)
			self.assertEqual(out["verdict"], base["verdict"])
			self.assertEqual((out["criteria_passed"], out["criteria_total"], out["escalate"]), (base["criteria_passed"], base["criteria_total"], base["escalate"]))


class TestTheReport(unittest.TestCase):
	def summary(self, script, line):
		task_data = {"verdict": [], "head_sha": "abcdef123456", **({"unit_tests_line": line} if line else {})}
		scope = {"instance": None, "frappe": SimpleNamespace(), "result": {}, "task_data": task_data}
		exec(script, scope)
		return scope["result"]["comment_summary"]

	def test_the_pr_comment_summary_gets_the_line_after_what_was_there(self):
		new = patch_.prepare(PREPARE_STAGING)
		text = self.summary(new, "Unit tests: passed, run by the coding agent on this commit")
		self.assertTrue(text.startswith("Run on abcdef12."))
		self.assertTrue(text.endswith(" Unit tests: passed, run by the coding agent on this commit."))

	def test_without_a_line_the_summary_is_as_it_was(self):
		self.assertEqual(self.summary(patch_.prepare(PREPARE_STAGING), None), self.summary(PREPARE_STAGING, None))

	def comment(self, line):
		new = patch_.comment("if True:\n" + COMMENT_TEXT_NEW + "    _text += ' end'\n")
		scope = {"_passed": 1, "_testable": [1], "_skipped": [], "_verdict": [1], "task_data": {"unit_tests_line": line} if line else {}}
		exec(new, scope)
		return scope["_text"]

	def test_the_work_item_comment_gets_the_line_before_what_follows_it(self):
		text = self.comment("Unit tests: failed, run by the coding agent on this commit: t (a)")
		self.assertTrue(text.startswith("<b>Testing Agent</b><br>Acceptance test: 1 of 1 criteria passed."))
		self.assertIn("<br>Unit tests: failed, run by the coding agent on this commit: t (a).", text)
		self.assertTrue(text.endswith(" end"))

	def test_without_a_line_the_work_item_comment_is_as_it_was(self):
		self.assertEqual(self.comment(None), "<b>Testing Agent</b><br>Acceptance test: 1 of 1 criteria passed. end")


class TestThePatch(unittest.TestCase):
	def test_each_script_is_changed_once_and_a_changed_one_is_left_alone(self):
		measure_text, verdict_text = fixture("measure_the_pr.py.txt"), unit_patch.verdict(fixture("compute_verdict.py.txt"))
		for change, text in ((patch_.measure, measure_text), (patch_.verdict, verdict_text), (patch_.prepare, PREPARE_STAGING),
				(patch_.comment, "if x:\n" + COMMENT_TEXT_NEW)):
			new = change(text)
			self.assertIsNotNone(new)
			compile(new, "script", "exec")
			self.assertIsNone(change(new))  # already applied
			self.assertIsNone(change(""))
			self.assertIsNone(change(None))
		self.assertIsNone(patch_.verdict(fixture("compute_verdict.py.txt")))  # without the run_pr_tests patch there is no row to read it after
		self.assertIsNone(patch_.verdict(verdict_text.replace("_unit_rows[0].result", "_unit_rows[0].result2")))
		self.assertIsNone(patch_.comment("if x:\n    _text = 'edited by hand'\n"))

	def test_the_anchor_is_in_the_text_the_run_pr_tests_patch_writes(self):
		self.assertEqual(unit_patch.UNIT_RESULT.count(patch_.VERDICT_ANCHOR), 1)

	def test_the_prompt_step_is_extended_once(self):
		text = "5. x" + unit_patch.STEP + "\n6. Tag a test @ui y"
		new = patch_.prompt(text)
		self.assertIn("do not call run_pr_tests for it", new)
		self.assertIsNone(patch_.prompt(new))
		self.assertIsNone(patch_.prompt("5. x\n6. Tag a test @ui y"))
		self.assertIsNone(patch_.prompt(""))

	def test_the_measure_block_is_added_after_the_whole_stored_script(self):
		old = fixture("measure_the_pr.py.txt")
		self.assertTrue(patch_.measure(old).startswith(old.rstrip("\n")))

# Run by the Testing Agent acceptance suite.
