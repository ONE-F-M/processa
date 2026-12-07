"""call_method and get_value as Testing Agent tools: connector operations, optional arguments, the two scripts and the prompt step."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.agents_sandbox.sandbox import fast_actions, ops
from processa.patches.v1_0 import add_testing_agent_server_method_tools as tools_patch

BRIEF = {"target_app": "processa", "git_branch": "staging", "work_item_description": "Test it.", "run_id": "run-1"}


class TestServerMethodTools(FrappeTestCase):
	def _call(self, action, params):
		ctx = {"instance": None, "task": SimpleNamespace(data={}), "operation": action, "bpmn_id": "b"}
		with patch.object(ops, "dispatch_error", return_value=None), \
				patch.object(ops, "sandbox_dispatch", return_value={"ok": True, "response": {"fine": True}}) as send, \
				patch.dict(frappe.flags, {"eval_origin": None}):
			return ops.dispatch_action({**BRIEF, **params}, ctx), send

	def test_both_are_fast_actions_and_the_operations_match_the_args(self):
		for op in tools_patch.OPERATIONS:
			self.assertIn(op["value"], fast_actions.SPEC_TOOL_ACTIONS)
			names = [f["name"] for f in op["fields"] if f["name"] in fast_actions.FAST_ACTION_ARGS[op["value"]]]
			self.assertEqual(names, list(fast_actions.FAST_ACTION_ARGS[op["value"]]))
			optional = {f["name"] for f in op["fields"] if not f["required"]}
			self.assertEqual(optional, fast_actions.OPTIONAL_ARGS[op["value"]])

	def test_call_method_sends_its_json_kwargs_as_an_object_and_leaves_out_what_the_map_left_empty(self):
		result, send = self._call("call_method", {"method": "processa.api.ping", "kwargs": json.dumps({"a": 1})})
		self.assertEqual(result, {"fine": True})
		self.assertEqual(send.call_args.args[4], {"method": "processa.api.ping", "kwargs": {"a": 1}, "run_id": "run-1"})

	def test_get_value_sends_fields_and_filters_parsed_and_limit_as_given(self):
		_r, send = self._call("get_value", {
			"doctype": "ToDo", "fields": '["name"]', "filters": '{"status": "Open"}', "limit": "5",
		})
		self.assertEqual(send.call_args.args[4], {
			"doctype": "ToDo", "fields": ["name"], "filters": {"status": "Open"}, "limit": "5", "run_id": "run-1",
		})

	def test_a_required_argument_is_still_refused_and_an_optional_one_that_is_empty_is_not_sent(self):
		with self.assertRaises(ops.AgentSandboxError):
			self._call("call_method", {})
		with self.assertRaises(ops.AgentSandboxError):
			self._call("get_value", {"doctype": "ToDo"})
		_r, send = self._call("call_method", {"method": "x.y", "kwargs": "", "role": ""})
		self.assertNotIn("role", send.call_args.args[4])
		self.assertNotIn("kwargs", send.call_args.args[4])

	def test_the_older_actions_keep_their_required_arguments(self):
		with self.assertRaises(ops.AgentSandboxError):
			self._call("browser_snapshot", {"url": "/app"})  # role is still required there

	def test_the_scripts_name_their_action_and_compile(self):
		for name, script in tools_patch.SCRIPTS.items():
			compile(script, name, "exec")
		self.assertIn('"call_method"', tools_patch.CALL_METHOD)
		self.assertIn('"get_value"', tools_patch.GET_VALUE)

	def test_the_prompt_step_goes_in_once_before_step_6_and_a_prompt_without_that_line_is_left_alone(self):
		prompt = "5. x\n6. Tag a test @ui y"
		new = tools_patch.patched(prompt)
		self.assertTrue(new.index("5c.") < new.index("6. Tag"))
		self.assertIsNone(tools_patch.patched(new))
		self.assertIsNone(tools_patch.patched("5. x\n7. other"))


MAP = (
	'<definitions><process><adHocSubProcess id="sandbox_tools" name="Tools"><scriptTask id="read_file" name="x"/></adHocSubProcess></process>'
	'<bpmndi:BPMNDiagram><bpmndi:BPMNPlane>'
	'<bpmndi:BPMNShape id="sandbox_tools_di" bpmnElement="sandbox_tools" isExpanded="true"><ns4:Bounds x="380" y="420" width="970" height="490"/></bpmndi:BPMNShape>'
	'<bpmndi:BPMNShape id="s" bpmnElement="read_file"><ns4:Bounds x="400" y="480" width="150" height="80"/></bpmndi:BPMNShape>'
	"</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></definitions>"
)


class TestMapTools(FrappeTestCase):
	def test_both_tools_land_on_the_tools_box_without_overlapping_and_take_no_run_id_from_the_model(self):
		new = tools_patch.map_xml(MAP)
		for tool in tools_patch.MAP_TOOLS:
			self.assertIn(f'<scriptTask id="{tool["tool_id"]}"', new)
			self.assertIn(f'<script>{tool["script"]}</script>', new)
			self.assertIn(f'bpmnElement="{tool["tool_id"]}"', new)
			self.assertNotIn("run_id", tool["properties"])
		bounds = re.findall(r'<ns4:Bounds x="(\d+)" y="(\d+)"', new)
		self.assertEqual(len(set(bounds)), len(bounds))

	def test_a_map_that_has_them_or_lacks_the_box_is_left_alone(self):
		self.assertIsNone(tools_patch.map_xml(tools_patch.map_xml(MAP)))
		self.assertIsNone(tools_patch.map_xml(MAP.replace("sandbox_tools", "other")))
		self.assertIsNone(tools_patch.map_xml(""))


class TestFullBox(FrappeTestCase):
	def test_a_full_box_grows_by_a_row_instead_of_refusing_the_tool(self):
		from processa.agents_sandbox.sandbox import map_tools

		xml = MAP.replace('height="490"', 'height="140"')  # one row high: the read_file shape fills it
		self.assertIsNone(map_tools.free_slot(xml))
		new = map_tools.add_script_tool(xml, "extra", "Extra", "Sandbox Tool: Extra", "d", {})
		self.assertIn('<scriptTask id="extra"', new)
		self.assertIn('height="240"', new)
