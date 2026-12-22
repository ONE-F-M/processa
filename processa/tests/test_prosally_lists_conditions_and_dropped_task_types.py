# Copyright (c) 2026, one-fm and contributors
"""ProsAlly lists the conditions saved by a change and names the task types a redraw left plain."""

import pathlib
from types import ModuleType

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_applies_a_confirmed_change_or_says_why as earlier
from processa.patches.v1_0 import prosally_lists_conditions_and_names_dropped_task_types as fix

DATA = pathlib.Path(fix.__file__).parent / "data"
BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"


def _library(data_file, *patches):
	text = (DATA / data_file).read_text()
	for patched in patches:
		text = patched(text)
	module = ModuleType(data_file)
	module.frappe = frappe
	exec(text, module.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	return module


REPLIES = _library("prosally_lib_replies.py", earlier.patched_replies, fix.patched_replies)
MAP_XML = _library("prosally_lib_map_xml.py", earlier.patched_map_xml, fix.patched_map_xml)


def _map(body):
	return f'<bpmn:definitions xmlns:bpmn="{BPMN}"><bpmn:process id="p">{body}</bpmn:process></bpmn:definitions>'


STEPS = (
	'<bpmn:scriptTask id="c" name="Check Balance"/><bpmn:userTask id="u" name="Leave Form"/>'
	'<bpmn:exclusiveGateway id="g" name="Balance &#62; 5?"/>'
)
FLOW = '<bpmn:sequenceFlow id="f" sourceRef="g" targetRef="u">{}</bpmn:sequenceFlow>'
CONDITION = "<bpmn:conditionExpression>balance &gt; 5</bpmn:conditionExpression>"
ADD_PATH = [{"op": "add", "type": "sequenceFlow", "id": "f", "from": "g", "to": "u"}]


class TestConditionsAfterOperations(FrappeTestCase):
	def test_a_condition_on_a_new_path_is_listed(self):
		text = REPLIES.describe_changes(_map(STEPS), _map(STEPS + FLOW.format(CONDITION)), ADD_PATH)
		self.assertIn('Set the condition on the path from "Balance > 5?" to "Leave Form" to: balance > 5', text)

	def test_no_condition_line_without_a_condition(self):
		text = REPLIES.describe_changes(_map(STEPS), _map(STEPS + FLOW.format("")), ADD_PATH)
		self.assertNotIn("condition", text)


class TestDroppedTaskTypes(FrappeTestCase):
	PLAIN = '<bpmn:task id="c2" name="Check Balance"/><bpmn:task id="u2" name="Leave Form"/>'

	def test_typed_steps_drawn_as_plain_tasks_are_named(self):
		dropped = MAP_XML.task_types_dropped(_map(STEPS), _map(self.PLAIN))
		self.assertEqual(dropped, [("Leave Form", "userTask"), ("Check Balance", "scriptTask")])
		self.assertIn('"Check Balance" as a script task', MAP_XML.not_executable_reply(dropped))

	def test_steps_that_keep_their_type_or_a_new_drawing_report_nothing(self):
		self.assertEqual(MAP_XML.task_types_dropped(_map(STEPS), _map(STEPS)), [])
		self.assertEqual(MAP_XML.task_types_dropped("", _map(self.PLAIN)), [])


class TestScriptPatch(FrappeTestCase):
	SCRIPT = '    note = topology_note\n    r = "x" + _replies.not_done_note(_not_done) + _checked_note\n'

	def test_the_generate_script_names_the_dropped_types_once(self):
		script = fix.patched_generate(self.SCRIPT)
		self.assertIn("_xml_lib.task_types_dropped(", script)
		self.assertIn("_xml_lib.not_executable_reply(_dropped)", script)
		self.assertEqual(fix.patched_generate(script), script)
		self.assertEqual(fix.patched_generate("no anchors"), "no anchors")

	def test_the_libraries_are_patched_once(self):
		for data_file, before, patched in (
			("prosally_lib_replies.py", earlier.patched_replies, fix.patched_replies),
			("prosally_lib_map_xml.py", earlier.patched_map_xml, fix.patched_map_xml),
		):
			text = patched(before((DATA / data_file).read_text()))
			self.assertEqual(patched(text), text)
