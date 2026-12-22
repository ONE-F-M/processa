# Copyright (c) 2026, one-fm and contributors
"""The Logix debug stage finds the DocTypes a script and request refer to and shows the model their fields."""

import pathlib
from types import ModuleType

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import logix_debugger_reads_the_real_fields as fix

DATA = pathlib.Path(fix.__file__).parent / "data"


def _library(data_file, patched):
	module = ModuleType(data_file)
	module.frappe = frappe
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(patched((DATA / data_file).read_text()), module.__dict__)
	return module


REPLIES = _library("logix_lib_replies.py", fix.patched_replies)
DEBUG = _library("logix_lib_debug.py", fix.patched_debug)


class TestDoctypesAreFound(FrappeTestCase):
	def test_a_name_with_no_trigger_word_is_found(self):
		turn = REPLIES.doctype_inputs("Server Script, child table is not fetched", {}, "")
		self.assertIn("Server Script", turn["doctype_fields"])

	def test_a_name_the_script_quotes_is_found_with_its_child_tables(self):
		code = 'doc = frappe.get_doc("DocType", context_docname)'
		turn = REPLIES.doctype_inputs("the child table is not fetched", {}, "", code)
		self.assertEqual(turn["doctype_fields"]["DocType"]["child_tables"]["fields"]["doctype"], "DocField")

	def test_an_ordinary_sentence_opener_and_an_unknown_name_are_not_taken(self):
		turn = REPLIES.doctype_inputs("User cannot see it. Zzz Not A Thing is missing.", {}, "")
		self.assertEqual(turn["doctype_fields"], {})


class TestDebugPrompt(FrappeTestCase):
	def test_the_prompt_carries_the_real_fields(self):
		turn = {
			"script_text": "x = 1",
			"doctype_fields": {"ToDo": {"fields": ["status"], "child_tables": {}}},
		}
		prompt = DEBUG._debug_prompt(turn, "script_task")
		self.assertIn("Real fields and child tables", prompt)
		self.assertIn('"ToDo":{"fields":["status"]', prompt)

	def test_no_doctypes_adds_nothing(self):
		self.assertNotIn("Real fields", DEBUG._debug_prompt({"script_text": "x = 1"}, "script_task"))


class TestSiteTexts(FrappeTestCase):
	def test_build_context_passes_the_editors_script_once(self):
		script = f'    **_replies.doctype_inputs(task_data.get("user_text"), {fix.CALL_OLD}'
		patched = fix.patched_build_context(script)
		self.assertIn('task_data.get("original_script_content")', patched)
		self.assertEqual(fix.patched_build_context(patched), patched)

	def test_every_edit_runs_once_and_skips_other_text(self):
		for data_file, patched in (
			("logix_lib_replies.py", fix.patched_replies),
			("logix_lib_debug.py", fix.patched_debug),
		):
			once = patched((DATA / data_file).read_text())
			self.assertEqual(patched(once), once)
			self.assertEqual(patched("other"), "other")
		prompt = fix.patched_prompt("You debug.")
		self.assertIn(fix.RULE, prompt)
		self.assertEqual(fix.patched_prompt(prompt), prompt)
