# Copyright (c) 2026, one-fm and contributors
"""A small edit on a non-executable map keeps the type and settings of the steps already configured."""

import re
from types import SimpleNamespace
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_keeps_configured_steps_on_a_plain_map as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_applies_a_confirmed_change_or_says_why import patched_map_xml
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL">'
	'<bpmn:process id="p" isExecutable="{0}"><bpmn:userTask id="ask"/><bpmn:task id="plain"/>'
	'<bpmn:subProcess id="sub"><bpmn:scriptTask id="inner"/></bpmn:subProcess></bpmn:process></bpmn:definitions>'
)
ANSWER = "I'll make the current process executable and keep every step, arrow, lane and setting.\n\nShall I go ahead?"


def _library(data_file, edits, before=str):
	text = with_edits(before((DATA / data_file).read_text()), edits)
	scope = {"frappe": frappe}
	exec(text, scope)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	return SimpleNamespace(**scope)


def _ir():
	return {
		"nodes": [
			{"id": "ask", "type": "userTask", "name": "Ask"},
			{"id": "plain", "type": "serviceTask", "name": "Plain"},
			{"id": "new", "type": "userTask", "name": "New", "config": {"x": 1}},
			{
				"id": "sub",
				"type": "subProcess",
				"children": {"nodes": [{"id": "inner", "type": "scriptTask"}]},
			},
		]
	}


class TestConfiguredStepsOnAPlainMap(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.layout = _library("prosally_lib_layout.py", fix.LAYOUT_EDITS)
		cls.map_xml = _library("prosally_lib_map_xml.py", fix.MAP_EDITS, patched_map_xml)

	def _compiled(self, executable):
		ir = _ir()
		lost = self.map_xml.keep_process_kind(ir, MAP.format(executable))
		self.layout.use_none_tasks(ir)
		ask, plain, new, sub = ir["nodes"]
		return [n["type"] for n in (ask, plain, new, sub["children"]["nodes"][0])], ir, lost

	def test_only_steps_that_already_have_their_type_keep_it(self):
		kinds, ir, lost = self._compiled("false")
		self.assertEqual(kinds, ["userTask", "task", "task", "scriptTask"])
		self.assertEqual(lost, [("Plain", "serviceTask"), ("New", "userTask")])
		self.assertNotIn("config", ir["nodes"][2])

	def test_the_mark_does_not_reach_the_compiler(self):
		for executable in ("false", "true"):
			self.assertNotIn("keep_type", str(self._compiled(executable)[1]))

	def test_an_executable_map_is_left_alone(self):
		self.assertEqual(self._compiled("true")[0], ["userTask", "serviceTask", "userTask", "scriptTask"])

	def test_replacing_every_task_still_makes_them_plain(self):
		ir = {"executable": False, **_ir()}
		self.layout.use_none_tasks(ir)
		self.assertEqual({n["type"] for n in ir["nodes"][:3]}, {"task"})


class TestPromptAndEvalCase(FrappeTestCase):
	def test_the_new_check_reads_the_reply(self):
		self.assertRegex(ANSWER, fix.NEW_CHECK)
		self.assertIsNone(re.search(fix.OLD_CHECK, ANSWER))
		self.assertNotRegex("I'll draw it from scratch and " + fix.PROMPT_OLD, fix.NEW_CHECK)
		self.assertNotRegex(ANSWER + ' You can also reply "draw only".', fix.NEW_CHECK)

	def test_execute_edits_both_libraries_the_prompt_and_the_case(self):
		with (
			mock.patch.object(fix, "apply_edits") as scripts,
			mock.patch.object(fix, "edit_prompt") as prompt,
			mock.patch("frappe.db.get_value", return_value="config"),
			mock.patch("frappe.db.set_value") as stored,
			mock.patch("frappe.get_all", return_value=["case"]),
		):
			fix.execute()
		self.assertEqual([c.args[1] for c in scripts.call_args_list], [s for s, _, _ in fix.SCRIPT_EDITS])
		prompt.assert_called_once_with("config", "intent_classifier", fix.PROMPT_EDITS, fix.PROMPT_MARKER)
		stored.assert_called_once_with(
			"AI Eval Assertion", {"parent": "case", "value": fix.OLD_CHECK}, "value", fix.NEW_CHECK
		)
