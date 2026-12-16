# Copyright (c) 2026, one-fm and contributors
"""A Libraries box: an ad-hoc sub-process marked spiffworkflow:scriptLibrary that holds library script tasks."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from SpiffWorkflow.util.task import TaskState

from processa.ai_agent_registry.definitions.logix.tools import _reviewer_system
from processa.ai_agent_security.code_checks.script_gate import collect_script_security_violations
from processa.patches.v1_0 import logix_library_contract_def_only as def_only_patch
from processa.patches.v1_0 import logix_library_script_contract as contract_patch
from processa.processa_engine import engine
from processa.processa_engine.compiler.extensions import extract_script_task_config
from processa.processa_engine.engine import script_engine

LIBRARIES_MAP = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="P1" isExecutable="true">
    <bpmn:startEvent id="start"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="start" targetRef="end" />
    <bpmn:endEvent id="end"><bpmn:incoming>f1</bpmn:incoming></bpmn:endEvent>
    <bpmn:adHocSubProcess id="libraries" name="Libraries" spiffworkflow:scriptLibrary="true">
      <bpmn:scriptTask id="lib" name="Replies" spiffworkflow:serverScript="P: Lib Replies" />
    </bpmn:adHocSubProcess>
  </bpmn:process>
</bpmn:definitions>"""


class TestLibrariesBoxRun(FrappeTestCase):
	def test_instance_completes_without_running_a_library(self):
		spec_dict, subprocess_specs = engine.parse_bpmn(LIBRARIES_MAP, "P1")
		wf = engine.create_workflow(spec_dict, subprocess_specs)
		wf.do_engine_steps()

		self.assertTrue(wf.is_completed())
		ran = {t.task_spec.name for t in wf.get_tasks(state=TaskState.COMPLETED)}
		self.assertNotIn("lib", ran)
		self.assertNotIn("libraries", ran)

	def test_library_in_the_box_is_still_known_to_import_script(self):
		config = extract_script_task_config(LIBRARIES_MAP)
		self.assertEqual(config["lib"]["serverScript"], "P: Lib Replies")


CALLER_MAP = LIBRARIES_MAP.replace(
	'<bpmn:adHocSubProcess id="libraries"',
	'<bpmn:scriptTask id="caller" spiffworkflow:serverScript="P: Caller" />\n    <bpmn:adHocSubProcess id="libraries"',
)
SCRIPTS = {
	"P: Caller": 'lib = import_script("P: Lib Replies")\n',
	"P: Lib Replies": 'def rename(name):\n\tfrappe.db.set_value("ToDo", name, "status", "Closed")\n',
}


def _approved_for_the_caller(process, script_task, server_script):
	return frozenset({"frappe.db.set_value"}) if script_task == "caller" else frozenset()


class TestLibraryApprovalAgrees(FrappeTestCase):
	def setUp(self):
		super().setUp()
		for name, script in SCRIPTS.items():
			frappe.get_doc(
				{"doctype": "Server Script", "name": name, "script_type": "API", "script": script}
			).db_insert()

	def test_loading_a_library_agrees_with_the_deploy_check(self):
		approvals = patch(
			"processa.ai_agent_security.code_checks.script_gate.approved_request_names",
			side_effect=_approved_for_the_caller,
		)
		with approvals, patch.object(script_engine, "process_of", return_value="P"):
			deployable = not collect_script_security_violations(CALLER_MAP, "P")
			tasks = extract_script_task_config(CALLER_MAP)
			try:
				script_engine.make_import_script(frappe._dict(), tasks)("P: Lib Replies")
				loads = True
			except frappe.ValidationError:
				loads = False
		self.assertEqual(deployable, loads)


class TestLogixLibraryContract(FrappeTestCase):
	def test_reviewer_uses_the_library_contract_only_for_a_library(self):
		with patch("frappe.db.get_value", side_effect=lambda doctype, name, field: f"[{name}]"):
			self.assertIn("[bpmn-library-script-contract]", _reviewer_system({}, "script_task", True))
			self.assertIn("[bpmn-script-task-contract]", _reviewer_system({}, "script_task", False))
			self.assertIn("[bpmn-agent-tool-contract]", _reviewer_system({}, "agent_tool", False))

	def test_writer_prompt_edits_apply_once(self):
		xml = (
			'<bpmn:serviceTask id="classify_intent" aiUserPrompt="**Shape kind:** {{ shape_kind }}&#10;" />'
			'<bpmn:serviceTask id="write_script" aiSystemPrompt="script_task, or `x` when it says agent_tool. Never"'
			' aiUserPrompt="**Shape kind:** {{ shape_kind }}&#10;**Script Task:**"></bpmn:serviceTask>'
		)
		once = contract_patch.writer_prompt(xml)
		self.assertIn("load `bpmn-library-script-contract` instead", once)
		self.assertIn("{% if turn.process_context.is_library %}**Is library:** yes.", once)
		self.assertEqual(once.count("**Is library:**"), 1)
		self.assertTrue(
			once.startswith(
				'<bpmn:serviceTask id="classify_intent" aiUserPrompt="**Shape kind:** {{ shape_kind }}&#10;" />'
			)
		)
		self.assertEqual(contract_patch.writer_prompt(once), once)
		self.assertEqual(contract_patch.writer_prompt("<bpmn:definitions />"), "<bpmn:definitions />")

	def test_review_script_skips_the_dry_run_for_a_library(self):
		script = (
			'_contract_skill = "bpmn-agent-tool-contract" if shape_kind == "agent_tool" else "bpmn-script-task-contract"\n'
			'if _valid and shape_kind == "script_task":\n'
			"    dry_run(code, turn)\n"
		)
		once = contract_patch.review_script(script)
		self.assertIn('_is_library = bool((turn.get("process_context") or {}).get("is_library"))', once)
		self.assertIn('"bpmn-library-script-contract" if _is_library else', once)
		self.assertIn('if _valid and shape_kind == "script_task" and not _is_library:', once)
		self.assertEqual(contract_patch.review_script(once), once)

	def test_review_script_skips_the_dry_run_when_it_also_checks_the_python_block(self):
		script = (
			'_contract_skill = "bpmn-agent-tool-contract" if shape_kind == "agent_tool" else "bpmn-script-task-contract"\n'
			'    if _valid and _py_block and shape_kind == "script_task":\n'
			"        dry_run(code, turn)\n"
		)
		once = contract_patch.review_script(script)
		self.assertIn('if _valid and _py_block and shape_kind == "script_task" and not _is_library:', once)
		self.assertEqual(contract_patch.review_script(once), once)

	def test_review_script_without_the_contract_line_is_unchanged(self):
		script = 'if _valid and shape_kind == "script_task":\n    dry_run(code, turn)\n'
		self.assertEqual(contract_patch.review_script(script), script)


class TestLibraryContractMatchesTheDeployCheck(FrappeTestCase):
	def test_the_contract_says_only_def_statements(self):
		def_only_patch.execute()
		body = frappe.db.get_value("AI Skill", "bpmn-library-script-contract", "body")
		self.assertIn("Only `def` statements at the top level", body)
		self.assertNotIn("and constants they use", body)
		self.assertIn("Clean up text a model sent back.", body)
