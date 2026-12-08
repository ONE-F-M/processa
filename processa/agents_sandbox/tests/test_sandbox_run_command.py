# Copyright (c) 2026, one-fm and contributors
"""run_command reaches the sandbox as its own session command, settles on the sandbox's command status, and its tool is
added to each coding agent map once."""

from __future__ import annotations

import html
import json
import re
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.agents_sandbox.sandbox import ops
from processa.agents_sandbox.sandbox import session as sessions
from processa.agents_sandbox.tests.test_agent_sandbox_session import SessionCase
from processa.api import agent_callback
from processa.patches.v1_0.coding_agents_run_yarn_commands import with_run_command

START = "processa.agents_sandbox.sandbox.job.start_execution"


class TestRunCommandInASession(SessionCase):
	def _run(self, state="submitted"):
		return frappe.get_doc({
			"doctype": "Agent Sandbox Run", "state": state, "target_app": "processa", "action": "run_command",
			"request_payload": json.dumps({"action": "run_command"}),
		}).insert(ignore_permissions=True)  # test fixture row

	def test_run_command_is_queued_as_its_own_kind_with_its_arguments(self):
		run = self._run()
		payload = {"work_item_id": "WI-CMD-1", "target_app": "processa", "git_branch": "staging", "agent_name": "Dev Agent", "work_item_description": "Add a package"}
		args = {"command": "yarn_install", "path": "spiff"}
		with patch(START, return_value="projects/p/locations/l/jobs/j/executions/e1"):
			ops._slow_action_in_session(run, "run_command", payload, args)
		command = frappe.get_all(sessions.COMMAND, filters={"run": run.name}, fields=["kind", "action", "payload"])[0]
		self.assertEqual((command.kind, command.action), ("run_command", "run_command"))
		self.assertEqual(json.loads(command.payload)["args"], args)

	def _settled(self, result):
		run = self._run(state="running")
		with patch.object(agent_callback, "enqueue_resume"), patch.object(ops, "retry_dispatch") as retry:
			agent_callback._settle(run, {**result, "correlation_id": run.name})
		run.reload()
		return run, retry, agent_callback._sandbox_run_answer(run)

	def test_a_passed_command_completes_the_run(self):
		run, _retry, answer = self._settled({"status": "command_passed", "command": "yarn_install", "exit_code": 0, "timed_out": False, "output_tail": "Done in 3s."})
		self.assertEqual(run.state, "completed")
		self.assertTrue(answer.startswith("run_command passed: "))
		self.assertIn("Done in 3s.", answer)

	def test_a_failed_command_goes_to_the_agent_with_its_exit_code_and_output(self):
		run, retry, answer = self._settled({"status": "command_failed", "command": "yarn_install", "exit_code": 1, "timed_out": False, "output_tail": "error Couldn't find package"})
		self.assertEqual((run.state, run.failure_class), ("failed", "code"))
		self.assertTrue(run.error_message.endswith("exit code 1"))
		retry.assert_not_called()
		self.assertTrue(answer.startswith("run_command failed: "))
		self.assertIn('"exit_code": 1', answer)
		self.assertIn("error Couldn't find package", answer)

	def test_a_refused_command_tells_the_agent_why(self):
		refusal = "command 'rm' is not allowed. Allowed commands: yarn_build, yarn_install, yarn_install_check, yarn_lint."
		run, retry, answer = self._settled({"error": refusal})
		self.assertEqual(run.state, "failed")
		self.assertTrue(run.error_message.endswith(refusal))
		retry.assert_not_called()
		self.assertIn(refusal, answer)

	def test_run_command_is_never_retried_by_itself(self):
		run = self._run(state="failed")
		run.failure_class = "infra"
		self.assertFalse(ops.retry_eligible(run))


TOOL_PARAMS = html.escape(json.dumps({
	"properties": {"target_app": {"type": "string"}, "git_branch": {"type": "string"}, "work_item_description": {"type": "string"}},
	"required": ["target_app", "git_branch", "work_item_description"],
}), quote=True)
CONNECTOR_PARAMS = html.escape(json.dumps({"target_app": "{{ task_data.target_app }}"}), quote=True)
PREFIXED_MAP = f"""<bpmn:definitions xmlns:bpmn="b" xmlns:bpmndi="d" xmlns:dc="c" xmlns:spiffworkflow="s"><bpmn:process id="p"><bpmn:adHocSubProcess id="tools">
      <bpmn:serviceTask id="run_tests" name="Run the test suite" spiffworkflow:operation="run_tests" spiffworkflow:connectorParams="{CONNECTOR_PARAMS}" spiffworkflow:aiToolParams="{TOOL_PARAMS}">
        <bpmn:documentation>Run the tests.</bpmn:documentation>
      </bpmn:serviceTask>
</bpmn:adHocSubProcess></bpmn:process><bpmndi:BPMNDiagram id="dg"><bpmndi:BPMNPlane id="pl" bpmnElement="p">
      <bpmndi:BPMNShape id="di_run_tests" bpmnElement="run_tests">
        <dc:Bounds x="690" y="440" width="120" height="70"/>
      </bpmndi:BPMNShape>
</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"""
DEFAULT_NAMESPACE_MAP = (
	PREFIXED_MAP.replace("bpmn:", "").replace("xmlns:bpmn=", "xmlns=").replace("spiffworkflow:", "ns1:").replace("xmlns:spiffworkflow=", "xmlns:ns1=")
	.replace("dc:Bounds", "ns4:Bounds").replace("xmlns:dc=", "xmlns:ns4=")
)


class TestRunCommandShape(FrappeTestCase):
	def test_each_map_style_gets_one_run_command_tool(self):
		for source in (PREFIXED_MAP, DEFAULT_NAMESPACE_MAP):
			out = with_run_command(source)
			self.assertEqual(out.count('id="run_command"'), 1)
			self.assertEqual(out.count('bpmnElement="run_command"'), 1)
			self.assertIn('operation="run_command"', out)
			self.assertIn('id="run_tests"', out)
			tool = json.loads(html.unescape(re.search(r'id="run_command"[^>]*aiToolParams="([^"]*)"', out).group(1)))
			self.assertEqual(tool["properties"]["command"]["enum"], ["yarn_install", "yarn_install_check", "yarn_build", "yarn_lint"])
			self.assertIn("command", tool["required"])
			self.assertEqual(with_run_command(out), out)

	def test_a_map_without_run_tests_is_left_alone(self):
		source = PREFIXED_MAP.replace('id="run_tests"', 'id="something_else"')
		self.assertEqual(with_run_command(source), source)
