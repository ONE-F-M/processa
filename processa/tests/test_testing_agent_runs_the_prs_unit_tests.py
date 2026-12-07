"""A unit-test criterion is checked with the PR's own tests: the patch applied to copies of the stored scripts and map, and what each edited
script decides. Plain unittest: the scripts run against a stand-in for frappe."""

import json
import os
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace

from processa.agents_sandbox.sandbox.ops import NO_AUTO_RETRY_ACTIONS
from processa.api.agent_callback import TEST_SITE_SUCCESS
from processa.patches.v1_0 import testing_agent_runs_the_prs_unit_tests as patch_

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


class FakeFrappe:
	def __init__(self, runs):
		self.runs = runs  # action -> result dict, or absent

	def get_all(self, doctype, filters=None, fields=None, **_kw):
		action = (filters or {}).get("action")
		if doctype == "Agent Sandbox Run" and action in self.runs:
			return [SimpleNamespace(result=json.dumps(self.runs[action]), state="completed", action=action, creation=0)]
		return []

	@staticmethod
	def parse_json(text):
		return json.loads(text)


def run_verdict(script, criteria, triage, runs):
	scope = {"frappe": FakeFrappe(runs), "instance": SimpleNamespace(name="i1"), "result": {},
		"task_data": {"criteria": criteria, "criteria_triage": triage, "review_tier": "sonnet"}}
	exec(script, scope)
	return scope["result"]


def run_triage(script, criteria):
	block = script[script.index("# Triage:"):]
	scope = {"task_data": {"criteria": criteria, "instruction": "Test it."}, "result": {}}
	exec("import re\n" + block, scope)
	return scope["result"]


UNIT = [{"id": "AC1", "label": "unit_test", "reason": ""}]


class TestMeasure(unittest.TestCase):
	def test_a_unit_test_criterion_counts_as_testable_and_the_instruction_names_it(self):
		script = patch_.measure(fixture("measure_the_pr.py.txt"))
		out = run_triage(script, ["AC1 A unit test covers the new rule", "AC2 Opens the form page"])
		self.assertEqual(out["testable_count"], 2)
		self.assertEqual([t["label"] for t in out["criteria_triage"]], ["unit_test", "ui"])
		self.assertEqual(out["criteria_triage"][0]["reason"], "")
		self.assertIn("own unit tests", out["instruction"])
		self.assertIn("AC1", out["instruction"])
		self.assertIn("run_pr_tests", out["instruction"])
		self.assertNotIn("Not testable here", out["instruction"])

	def test_other_labels_still_skip_and_both_notes_come_together(self):
		out = run_triage(patch_.measure(fixture("measure_the_pr.py.txt")),
			["AC1 A unit test covers it", "AC2 Needs a real iOS device", "AC3 Opens the page"])
		self.assertEqual(out["testable_count"], 2)
		self.assertIn("Not testable here, already decided: write no spec for AC2", out["instruction"])
		self.assertIn("own unit tests, not by a spec: AC1", out["instruction"])

	def test_it_is_applied_once_and_a_changed_script_is_left_alone(self):
		new = patch_.measure(fixture("measure_the_pr.py.txt"))
		self.assertIsNone(patch_.measure(new))
		self.assertIsNone(patch_.measure(fixture("measure_the_pr.py.txt").replace("_skip = [t", "_skipped = [t")))
		self.assertIsNone(patch_.measure(""))


class TestVerdict(unittest.TestCase):
	def verdict(self, unit, extra=None):
		script = patch_.verdict(fixture("compute_verdict.py.txt"))
		runs = {"run_pr_tests": unit} if unit is not None else {}
		return run_verdict(script, ["AC1 A unit test covers it"], UNIT, runs)["verdict"][0]

	def test_a_pass_needs_passing_tests_and_a_test_the_pr_itself_adds_or_changes(self):
		entry = self.verdict({"outcome": "passed", "modules": ["a.tests.test_a"], "tests_changed": ["a/tests/test_a.py"]})
		self.assertEqual(entry["result"], "Pass")
		self.assertIn("a.tests.test_a", entry["reason"])
		self.assertIn("a/tests/test_a.py", entry["reason"])
		self.assertEqual(entry["triage_label"], "unit_test")

	def test_a_failing_test_is_a_fail_with_its_name(self):
		entry = self.verdict({"outcome": "failed", "failing": ["test_x (a.T)"], "modules": ["a"], "tests_changed": []})
		self.assertEqual(entry["result"], "Fail")
		self.assertIn("test_x (a.T)", entry["reason"])
		self.assertEqual(entry["failing_assertion"], "test_x (a.T)")

	def test_passing_tests_the_pr_did_not_touch_do_not_prove_the_criterion(self):
		entry = self.verdict({"outcome": "passed", "modules": ["a"], "tests_changed": []})
		self.assertEqual((entry["result"], entry["reason_kind"]), ("Could not test", "not_testable"))
		self.assertIn("adds or changes none", entry["reason"])

	def test_no_covering_test_file_and_tests_not_run_are_could_not_test_with_their_own_reasons(self):
		none = self.verdict({"outcome": "no_tests", "modules": [], "tests_changed": ["x"]})
		self.assertEqual((none["result"], none["reason_kind"]), ("Could not test", "not_testable"))
		missing = self.verdict(None)
		self.assertEqual((missing["result"], missing["reason_kind"]), ("Could not test", "agent_failure"))

	def test_a_ui_criterion_is_decided_as_before_and_a_not_testable_label_keeps_its_reason(self):
		script = patch_.verdict(fixture("compute_verdict.py.txt"))
		out = run_verdict(script, ["AC1 Needs a phone", "AC2 Opens a page"],
			[{"id": "AC1", "label": "native_device", "reason": "Not tested: no phone."}, {"id": "AC2", "label": "ui", "reason": ""}], {})
		self.assertEqual(out["verdict"][0]["reason"], "Not tested: no phone.")
		self.assertEqual(out["verdict"][1]["reason_kind"], "agent_failure")  # no spec ran

	def test_it_is_applied_once_and_a_changed_script_is_left_alone(self):
		new = patch_.verdict(fixture("compute_verdict.py.txt"))
		self.assertIsNone(patch_.verdict(new))
		self.assertIsNone(patch_.verdict(fixture("compute_verdict.py.txt").replace('"not_testable"', '"not testable"', 1)))


class TestWiring(unittest.TestCase):
	def test_the_map_gets_one_tool_and_one_shape_and_stays_valid_xml(self):
		before = fixture("map_before.xml")
		new = patch_.map_xml(before)
		root = ET.fromstring(new.encode())
		ids = [el.get("id") for el in root.iter() if el.get("id")]
		self.assertEqual(ids.count("run_pr_tests"), 1)
		tool = next(el for el in root.iter() if el.get("id") == "run_pr_tests")
		self.assertEqual(tool.get("{http://spiffworkflow.org/bpmn/schema/1.0/core}operation"), "run_pr_tests")
		shape = next(el for el in root.iter() if el.get("bpmnElement") == "run_pr_tests")
		self.assertIsNotNone(shape)
		container = next(el for el in root.iter() if el.get("id") == "sandbox_tools")
		self.assertIn(tool, list(container))  # inside the Tools box
		self.assertIsNone(patch_.map_xml(new))
		self.assertIsNone(patch_.map_xml(before.replace('<scriptTask id="trigger_job"', '<scriptTask id="trigger_job2"')))

	def test_the_operation_the_session_kind_and_the_callback_status_agree(self):
		self.assertEqual(patch_.OPERATION["value"], "run_pr_tests")
		self.assertEqual(patch_.OPERATION["handlerPath"], "processa.agents_sandbox.sandbox.ops.dispatch_action")
		self.assertIn("run_id", [f["name"] for f in patch_.OPERATION["fields"]])
		self.assertEqual(TEST_SITE_SUCCESS["run_pr_tests"], "pr_tests_run")
		self.assertIn("run_pr_tests", NO_AUTO_RETRY_ACTIONS)
		path = os.path.join(os.path.dirname(__file__), "..", "agents_sandbox", "doctype", "agent_sandbox_session_command",
			"agent_sandbox_session_command.json")
		with open(path) as fh:
			kinds = next(f["options"] for f in json.load(fh)["fields"] if f["fieldname"] == "kind").split("\n")
		self.assertIn("run_pr_tests", kinds)

	def test_the_prompt_step_goes_in_once_before_step_6(self):
		new = patch_.prompt("5. x\n6. Tag a test @ui y")
		self.assertTrue(new.index("5f.") < new.index("6. Tag"))
		self.assertIsNone(patch_.prompt(new))
		self.assertIsNone(patch_.prompt("5. x\n7. other"))
