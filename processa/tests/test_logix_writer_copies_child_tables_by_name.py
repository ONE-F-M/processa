# Copyright (c) 2026, one-fm and contributors
"""The Logix reference tool names child DocTypes and keeps what it looked up for the writer."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import logix_writer_copies_child_tables_by_name as fix
from processa.processa_engine.agent_runtime import turn_state
from processa.tests.library import library

TOOL = (
	"if _doctype:\n"
	"    if True:\n"
	"        _meta = frappe.get_meta(_doctype)\n"
	"        _fields = []\n"
	"        for _f in _meta.fields:\n"
	"            if True:\n"
	"                _fields.append({\n"
	'                    "fieldname": _f.fieldname,\n' + fix.REQD_OLD + fix.RESULT_OLD
)


class TestReferenceTool(FrappeTestCase):
	def _run(self, known):
		result, kept = {}, {}
		scope = {
			"frappe": frappe,
			"import_script": lambda name: library("logix_lib_replies.py"),
			"context_docname": "conversation",
			"_doctype": "DocType",
			"result": result,
		}
		with (
			patch.object(turn_state, "get_turn", return_value={"doctype_fields": known}),
			patch.object(turn_state, "update_turn", side_effect=lambda name, **values: kept.update(values)),
		):
			# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
			exec(fix.patched_reference(TOOL), scope)
		return result, kept

	def test_a_table_field_names_its_child_doctype(self):
		result, _kept = self._run({})
		options = {f["fieldname"]: f.get("options") for f in result["fields"]}
		self.assertEqual(options["fields"], "DocField")
		self.assertIsNone(options["module"])

	def test_the_lookup_is_kept_for_the_writer_beside_what_was_known(self):
		_result, kept = self._run({"ToDo": {}})
		self.assertIn("ToDo", kept["doctype_fields"])
		tables = kept["doctype_fields"]["DocType"]["child_tables"]
		self.assertIn("fieldname", tables["fields"]["fields"])

	def test_the_edit_runs_once_and_skips_other_text(self):
		once = fix.patched_reference(TOOL)
		self.assertEqual(fix.patched_reference(once), once)
		self.assertEqual(fix.patched_reference("other"), "other")


class TestPromptRules(FrappeTestCase):
	def test_each_rule_is_added_once(self):
		for rule in (fix.ORCHESTRATOR_RULE, fix.WRITER_RULE):
			once = fix.patched_prompt("You are Logix.", rule)
			self.assertIn(rule, once)
			self.assertEqual(fix.patched_prompt(once, rule), once)
