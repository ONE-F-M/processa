"""Dev Agent Write A2A Result keeps passed, failed and not run apart. Plain unittest: the stored script runs against a stand-in for frappe."""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from processa.patches.v1_0 import dev_agent_result_reports_tests_not_run as patch_

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def stored_script():
	with open(os.path.join(HERE, "dev_agent_write_a2a_result.py.txt")) as fh:
		return fh.read()


def run_row(state="completed", test_outcome=None, action="run_tests", pr_url=None):
	return SimpleNamespace(
		state=state, pr_url=pr_url, error_message=None, test_outcome=test_outcome,
		request_payload=json.dumps({"action": action}),
	)


class FakeFrappe:
	def __init__(self, rows):
		self.rows, self.saved = rows, {}
		self.db = SimpleNamespace(get_value=lambda *_a, **_k: "worker", set_value=lambda _dt, _name, values: self.saved.update(values))

	def get_all(self, *_a, **_k):
		return self.rows

	def get_doc(self, *_a):
		return None

	parse_json = staticmethod(json.loads)
	as_json = staticmethod(json.dumps)


def answer(script, rows):
	frappe = FakeFrappe(rows)
	scope = {"frappe": frappe, "context_docname": "A2A-1", "dev_agent_result": "done", "result": {}}
	delegation = SimpleNamespace(sync_from_task=lambda _task: None)
	with mock.patch.dict(sys.modules, {"processa.a2a": SimpleNamespace(delegation=delegation)}):
		exec(script, scope)
	return json.loads(frappe.saved["result"])


class TestDevAgentResultReportsTestsNotRun(unittest.TestCase):
	def setUp(self):
		self.old = stored_script()
		self.new = patch_.script(self.old)

	def test_the_script_before_the_patch_reports_a_not_run_run_as_passed(self):
		self.assertIs(answer(self.old, [run_row(test_outcome="Not Run")])["tests_passed"], True)

	def test_a_not_run_run_is_neither_passed_nor_failed(self):
		out = answer(self.new, [run_row(test_outcome="Not Run")])
		self.assertIsNone(out["tests_passed"])
		self.assertEqual(out["test_outcome"], "Not Run")

	def test_a_passed_run_reads_as_before(self):
		out = answer(self.new, [run_row(test_outcome="Passed")])
		self.assertEqual((out["tests_passed"], out["test_outcome"]), (True, "Passed"))

	def test_a_failed_run_reads_as_failed_even_when_its_row_is_completed(self):
		out = answer(self.new, [run_row(state="completed", test_outcome="Failed")])
		self.assertEqual((out["tests_passed"], out["test_outcome"]), (False, "Failed"))

	def test_a_row_written_before_the_field_existed_falls_back_to_its_state(self):
		self.assertIs(answer(self.new, [run_row(state="completed")])["tests_passed"], True)
		self.assertIs(answer(self.new, [run_row(state="failed")])["tests_passed"], False)

	def test_the_last_run_tests_row_decides(self):
		rows = [run_row(test_outcome="Failed"), run_row(test_outcome="Not Run")]
		self.assertIsNone(answer(self.new, rows)["tests_passed"])

	def test_no_run_tests_row_leaves_both_null(self):
		out = answer(self.new, [run_row(action="open_pull_request", pr_url="https://x/pull/1")])
		self.assertEqual((out["tests_passed"], out["test_outcome"], out["pull_request"]), (None, None, "https://x/pull/1"))


class TestThePatch(unittest.TestCase):
	def test_it_changes_the_script_once_and_leaves_a_changed_one_alone(self):
		new = patch_.script(stored_script())
		self.assertIsNotNone(new)
		compile(new, "script", "exec")
		self.assertIsNone(patch_.script(new))
		self.assertIsNone(patch_.script(""))
		self.assertIsNone(patch_.script(None))
		self.assertIsNone(patch_.script("edited by hand"))

# Run by the Testing Agent acceptance suite.
