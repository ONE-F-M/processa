# Copyright (c) 2026, one-fm and contributors
"""ProsAlly counts an empty lane or a changed condition as a change, keeps new settings and names a refused task type."""

import pathlib
from types import ModuleType

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_applies_a_confirmed_change_or_says_why as fix

DATA = pathlib.Path(fix.__file__).parent / "data"
BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
SPIFF = "http://spiffworkflow.org/bpmn/schema/1.0/core"


def _library(data_file, patched):
	module = ModuleType(data_file)
	module.frappe = frappe
	exec(patched((DATA / data_file).read_text()), module.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	return module


REPLIES = _library("prosally_lib_replies.py", fix.patched_replies)
MAP_XML = _library("prosally_lib_map_xml.py", fix.patched_map_xml)


def _map(lanes="", condition="", default="", task_attrs="", process_attrs='isExecutable="false"'):
	return (
		f'<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="{BPMN}" xmlns:spiffworkflow="{SPIFF}">'
		f'<bpmn:process id="p" {process_attrs}>{lanes}'
		'<bpmn:startEvent id="s" name="Start"/>'
		f'<bpmn:serviceTask id="t1" name="Email Team" {task_attrs}/>'
		f'<bpmn:exclusiveGateway id="g" name="Approved?" {default}/>'
		'<bpmn:endEvent id="e" name="End"/><bpmn:endEvent id="r" name="Rejected"/>'
		'<bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="t1"/>'
		'<bpmn:sequenceFlow id="f2" sourceRef="t1" targetRef="g"/>'
		f'<bpmn:sequenceFlow id="f3" name="Yes" sourceRef="g" targetRef="e">{condition}</bpmn:sequenceFlow>'
		'<bpmn:sequenceFlow id="f4" name="No" sourceRef="g" targetRef="r"/>'
		"</bpmn:process></bpmn:definitions>"
	)


USER_LANE = (
	'<bpmn:lane id="user" name="User"><bpmn:flowNodeRef>s</bpmn:flowNodeRef>'
	"<bpmn:flowNodeRef>t1</bpmn:flowNodeRef><bpmn:flowNodeRef>g</bpmn:flowNodeRef>"
	"<bpmn:flowNodeRef>e</bpmn:flowNodeRef><bpmn:flowNodeRef>r</bpmn:flowNodeRef></bpmn:lane>"
)
EMPTY_LANE = '<bpmn:lane id="system" name="System (Automatic)"/>'
TWO_LANES = f'<bpmn:laneSet id="ls">{USER_LANE}{EMPTY_LANE}</bpmn:laneSet>'
ONE_LANE = f'<bpmn:laneSet id="ls">{USER_LANE}</bpmn:laneSet>'


class TestChangesAreCounted(FrappeTestCase):
	def test_removing_an_empty_lane_is_a_change(self):
		text = REPLIES.describe_changes(_map(TWO_LANES), _map(ONE_LANE))
		self.assertIn('Removed the lane "System (Automatic)".', text)
		self.assertNotIn("could not find any change", text)

	def test_an_empty_lane_before_another_lane_does_not_take_its_steps(self):
		lanes = REPLIES._lanes(_map(f'<bpmn:laneSet id="ls">{EMPTY_LANE}{USER_LANE}</bpmn:laneSet>'))
		self.assertEqual(lanes["System (Automatic)"], set())
		self.assertIn("t1", lanes["User"])

	def test_conditions_on_a_gateways_paths_are_listed(self):
		condition = "<bpmn:conditionExpression>approved == True</bpmn:conditionExpression>"
		text = REPLIES.describe_changes(_map(), _map(condition=condition, default='default="f4"'))
		self.assertIn('Set the condition on the path from "Approved?" to "End" to: approved == True', text)
		self.assertIn('Made the path from "Approved?" to "Rejected" the default path.', text)

	def test_an_unchanged_condition_is_not_listed_again(self):
		condition = "<bpmn:conditionExpression>approved == True</bpmn:conditionExpression>"
		text = REPLIES.describe_changes(_map(condition=condition), _map(condition=condition))
		self.assertIn("could not find any change", text)


class TestSettings(FrappeTestCase):
	def test_a_new_setting_is_kept_and_an_unmentioned_one_stays(self):
		old = _map(task_attrs='spiffworkflow:emailTo="old@x.com" spiffworkflow:emailSubject="Hello"')
		new = _map(task_attrs='spiffworkflow:emailTo="new@x.com"')
		merged, _removed = MAP_XML.transfer_properties(old, new)
		self.assertIn('emailTo="new@x.com"', merged)
		self.assertNotIn("old@x.com", merged)
		self.assertIn('emailSubject="Hello"', merged)


class TestRefusedTaskTypes(FrappeTestCase):
	def _ir(self):
		return {"nodes": [{"id": "t1", "name": "Email Team", "type": "userTask"}, {"id": "e", "type": "endEvent"}]}

	def test_a_task_type_asked_of_a_map_that_is_not_executable_is_named(self):
		ir = self._ir()
		lost = MAP_XML.keep_process_kind(ir, _map())
		self.assertEqual(lost, [("Email Team", "userTask")])
		self.assertIs(ir["executable"], False)
		reply = MAP_XML.not_executable_reply(lost)
		self.assertIn("This process is not executable, so I could not set the task type of", reply)
		self.assertIn('"Email Team" as a user task', reply)

	def test_an_executable_map_loses_nothing(self):
		ir = self._ir()
		self.assertEqual(MAP_XML.keep_process_kind(ir, _map(process_attrs='isExecutable="true"')), [])
		self.assertNotIn("executable", ir)

	def test_a_step_that_already_has_the_type_is_not_reported(self):
		ir = {"nodes": [{"id": "t1", "name": "Email Team", "type": "serviceTask"}]}
		self.assertEqual(MAP_XML.keep_process_kind(ir, _map()), [])


class TestScriptPatch(FrappeTestCase):
	SCRIPT = (
		"_kept = None\n_code_fixed = False\n"
		"    _xml_lib.keep_process_kind(ir_dict, current_xml)\n"
		'        if lint_fix:\n            if not _changed and lint_fix["fix"]:\n'
	)

	def test_the_modify_script_names_the_refused_types_once(self):
		script = fix.patched_modify(self.SCRIPT)
		self.assertIn("_typed_lost = _typed_lost + _xml_lib.keep_process_kind(ir_dict, current_xml)", script)
		self.assertIn("_xml_lib.not_executable_reply(_typed_lost)", script)
		self.assertEqual(fix.patched_modify(script), script)
		self.assertEqual(fix.patched_modify("no anchors"), "no anchors")

	def test_the_libraries_are_patched_once(self):
		for data_file, patched in (
			("prosally_lib_replies.py", fix.patched_replies),
			("prosally_lib_map_xml.py", fix.patched_map_xml),
		):
			text = patched((DATA / data_file).read_text())
			self.assertEqual(patched(text), text)
