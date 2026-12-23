# Copyright (c) 2026, one-fm and contributors
"""ProsAlly makes the open map executable in place and keeps every step, arrow, lane and setting."""

import json
import runpy
import tempfile
from pathlib import Path
from unittest import mock

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_makes_a_map_executable_in_place as fix
from processa.patches.v1_0.prosally_asks_executable_or_not import INCOMPLETE_NEW

PROMPT = "Rules\n" + INCOMPLETE_NEW + fix.CLASSIFIER_ANCHOR + "\n- Another rule.\n"
SCRIPT = (
	"x = 1\n"
	"if _ops_base:\n"
	"    _ops_parts = []\n"
	'reply = {"response": "I removed the label from " + name, "next": 1}\n'
)
CRITICAL = "- CRITICAL: When a diagram is open and the person asks to make or convert the current process executable"
REASON = "- In reason, never say the person already confirmed or approved anything unless an earlier message shows it."


def _run_script(script, ask, xml, phased=False):
	with tempfile.TemporaryDirectory() as folder:
		path = Path(folder) / "modify.py"
		path.write_text(script)
		return runpy.run_path(
			str(path),
			init_globals={
				"turn": {"user_text": ask},
				"current_xml": xml,
				"_phased": phased,
				"_ops_base": "base",
				"_label_xml": None,
				"name": "Approved",
			},
		)


class TestPrompt(FrappeTestCase):
	def _run_execute(self, prompt):
		store = {"text": prompt}

		def get_value(doctype, filters=None, fieldname=None, *args, **kwargs):
			if doctype == "AI Agent Configuration":
				return ("config", "model")
			if doctype == "AI Agent Sub Prompt":
				return ("row", store["text"])
			return None

		def set_value(doctype, name, fieldname, value, *args, **kwargs):
			if doctype == "AI Agent Sub Prompt":
				store["text"] = value

		with (
			mock.patch("frappe.db.get_value", side_effect=get_value),
			mock.patch("frappe.db.set_value", side_effect=set_value),
			mock.patch("frappe.get_all", return_value=[]),
		):
			fix.execute()
		return store["text"]

	def test_prompt_gets_both_lines_once_and_keeps_the_question_line(self):
		edited = self._run_execute(PROMPT)
		self.assertEqual(edited.count(CRITICAL), 1)
		self.assertEqual(edited.count(REASON), 1)
		self.assertIn("keep every step, arrow, lane and setting.", edited)
		self.assertIn(INCOMPLETE_NEW, edited)
		self.assertTrue(edited.index(fix.CLASSIFIER_ANCHOR) < edited.index(CRITICAL) < edited.index(REASON))
		self.assertEqual(self._run_execute(edited), edited)

	def test_nothing_runs_without_a_prosally_configuration(self):
		with (
			mock.patch("frappe.db.get_value", return_value=None),
			mock.patch.object(fix, "edit_prompt") as edit_prompt,
		):
			fix.execute()
		edit_prompt.assert_not_called()


class TestScriptEdit(FrappeTestCase):
	def test_script_edit_is_added_once_and_a_second_run_changes_nothing(self):
		script = fix.patched_modify(SCRIPT)
		self.assertNotEqual(script, SCRIPT)
		self.assertEqual(script.count("_exec_ask = "), 1)
		self.assertIn(fix.EXEC_REPLY, script)
		self.assertEqual(fix.patched_modify(script), script)

	def test_a_script_without_each_anchor_once_is_left_alone(self):
		self.assertEqual(fix.patched_modify("no anchors"), "no anchors")
		self.assertEqual(fix.patched_modify(SCRIPT + SCRIPT), SCRIPT + SCRIPT)


class TestBlock(FrappeTestCase):
	def setUp(self):
		self.script = fix.patched_modify(SCRIPT)
		self.xml = fix.configured_map()

	def test_convert_changes_only_is_executable(self):
		for ask in ("convert current process to executable", "Please make the process executable"):
			result = _run_script(self.script, ask, self.xml)
			self.assertEqual(result["_exec_xml"].replace('isExecutable="true"', 'isExecutable="false"'), self.xml)
			self.assertIn('isExecutable="true"', result["_exec_xml"])
			self.assertIn('name="formKey" value="leave_form"', result["_exec_xml"])
			self.assertIsNone(result["_ops_base"])
			self.assertEqual(result["_label_xml"], result["_exec_xml"])
			self.assertEqual(result["reply"]["response"], fix.EXEC_REPLY)

	def test_other_requests_change_nothing(self):
		for ask in ("add a step", "make it non-executable", "make it non executable"):
			result = _run_script(self.script, ask, self.xml)
			self.assertIsNone(result["_exec_xml"])
			self.assertEqual(result["_ops_base"], "base")
			self.assertIsNone(result["_label_xml"])
			self.assertEqual(result["reply"]["response"], "I removed the label from Approved")

	def test_a_map_already_executable_or_a_phased_turn_changes_nothing(self):
		ask = "convert current process to executable"
		done = self.xml.replace('isExecutable="false"', 'isExecutable="true"')
		self.assertIsNone(_run_script(self.script, ask, done)["_exec_xml"])
		self.assertIsNone(_run_script(self.script, ask, self.xml, phased=True)["_exec_xml"])


class TestEvalCase(FrappeTestCase):
	def _add(self, suite, exists):
		case = mock.MagicMock()
		with (
			mock.patch("frappe.db.get_value", return_value=suite),
			mock.patch("frappe.db.exists", return_value=exists),
			mock.patch("frappe.new_doc", return_value=case),
		):
			fix.add_eval_case("config", "model")
		return case

	def test_the_case_is_added_to_the_suite(self):
		case = self._add("suite", False)
		case.insert.assert_called_once()
		self.assertEqual(case.input_user_prompt, "convert current process to executable")
		self.assertIn('isExecutable="false"', json.loads(case.input_context)["current_xml"])
		self.assertIn("spiffworkflow:property", json.loads(case.input_context)["current_xml"])
		assertions = case.set.call_args_list[0].args[1]
		values = [a["value"] for a in assertions]
		self.assertIn(r'"action_intent"\s*:\s*"MODIFY_EXISTING"', values)
		self.assertIn(r"(?s)^(?!.*will be lost)", values)

	def test_the_case_is_skipped_when_the_suite_is_missing_or_the_title_exists(self):
		self._add(None, False).insert.assert_not_called()
		self._add("suite", True).insert.assert_not_called()
