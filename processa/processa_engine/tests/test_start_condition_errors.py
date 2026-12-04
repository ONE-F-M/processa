# Copyright (c) 2026, one-fm and contributors
"""A start condition that cannot be evaluated starts nothing, and the editor can check conditions before deploy."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.lookups import check_start_conditions

COMMENT_STARTS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_CondErrors" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="Start_Typo">
      <bpmn:outgoing>Flow_Typo</bpmn:outgoing>
      <bpmn:conditionalEventDefinition
          spiffworkflow:triggerDoctype="Comment" spiffworkflow:triggerType="After Insert">
        <bpmn:condition>comment_typ == "Comment"</bpmn:condition>
      </bpmn:conditionalEventDefinition>
    </bpmn:startEvent>
    <bpmn:startEvent id="Start_Other">
      <bpmn:outgoing>Flow_Other</bpmn:outgoing>
      <bpmn:conditionalEventDefinition
          spiffworkflow:triggerDoctype="Comment" spiffworkflow:triggerType="After Insert">
        <bpmn:condition>OTHER_CONDITION</bpmn:condition>
      </bpmn:conditionalEventDefinition>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_Typo" sourceRef="Start_Typo" targetRef="End_Typo" />
    <bpmn:sequenceFlow id="Flow_Other" sourceRef="Start_Other" targetRef="End_Other" />
    <bpmn:endEvent id="End_Typo"><bpmn:incoming>Flow_Typo</bpmn:incoming></bpmn:endEvent>
    <bpmn:endEvent id="End_Other"><bpmn:incoming>Flow_Other</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""


ERROR_LOG_START_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_ErrorLogStart" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="Start_ErrorLog">
      <bpmn:outgoing>Flow_1</bpmn:outgoing>
      <bpmn:conditionalEventDefinition
          spiffworkflow:triggerDoctype="Error Log" spiffworkflow:triggerType="After Insert">
        <bpmn:condition>no_such_field == "x"</bpmn:condition>
      </bpmn:conditionalEventDefinition>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_1" sourceRef="Start_ErrorLog" targetRef="End_1" />
    <bpmn:endEvent id="End_1"><bpmn:incoming>Flow_1</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""


def _deploy(xml: str) -> str:
	from processa.api.deploy import compile_process_model

	suffix = frappe.generate_hash(length=6)
	process_id = f"Process_CondErrors_{suffix}"
	process = frappe.get_doc(
		{
			"doctype": "Process",
			"process_name": f"cond-errors-{suffix}",
			"description": "start condition error test",
			"process_owner": "Administrator",
		}
	).insert()
	model = frappe.get_doc(
		{
			"doctype": "BPMN Process Model",
			"title": f"cond-errors-model-{suffix}",
			"process_id": process_id,
			"version": 1,
			"process_name": process.name,
			"bpmn_xml": xml.replace("PROCESS_ID", process_id),
		}
	)
	model.flags.skip_editability_check = True
	model.insert()
	compile_process_model(model.name)
	model.reload()
	model.db_set("is_active", 1)
	return model.name


class TestStartConditionErrors(FrappeTestCase):
	def setUp(self):
		super().setUp()
		patcher = patch("processa.processa_engine.triggers.start_queued_instance")
		patcher.start()
		self.addCleanup(patcher.stop)
		self.todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "condition error fixture", "allocated_to": "Administrator"}
		).insert()

	def _comment(self):
		return frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Comment",
				"reference_doctype": "ToDo",
				"reference_name": self.todo.name,
				"content": "a note",
			}
		).insert()

	def _instances(self, model_name: str) -> list:
		return frappe.get_all(
			"BPMN Process Instance", filters={"process_model": model_name}, pluck="start_event_id"
		)

	def _error_logs(self, model_name: str) -> list:
		return frappe.get_all(
			"Error Log",
			filters={"method": ["like", f"BPMN start condition failed: {model_name} / %"]},
			fields=["method", "error"],
		)

	def test_a_condition_that_raises_starts_nothing_and_logs_one_error(self):
		model_name = _deploy(COMMENT_STARTS_XML.replace("OTHER_CONDITION", "False"))

		self._comment()

		self.assertEqual(self._instances(model_name), [])
		logs = self._error_logs(model_name)
		self.assertEqual(
			[log.method for log in logs], [f"BPMN start condition failed: {model_name} / Start_Typo"]
		)
		self.assertIn('comment_typ == "Comment"', logs[0].error)
		self.assertIn("NameError", logs[0].error)

	def test_a_condition_that_is_false_starts_nothing_and_logs_nothing(self):
		model_name = _deploy(
			COMMENT_STARTS_XML.replace("comment_typ ==", "comment_type !=").replace(
				"OTHER_CONDITION", "False"
			)
		)

		self._comment()

		self.assertEqual(self._instances(model_name), [])
		self.assertEqual(self._error_logs(model_name), [])

	def test_another_start_event_still_starts_when_one_condition_raises(self):
		model_name = _deploy(COMMENT_STARTS_XML.replace("OTHER_CONDITION", 'comment_type == "Comment"'))

		self._comment()

		self.assertEqual(self._instances(model_name), ["Start_Other"])

	def test_a_failing_condition_on_an_error_log_start_logs_once_and_does_not_recurse(self):
		model_name = _deploy(ERROR_LOG_START_XML)

		frappe.log_error(title="unrelated failure", message="x")

		self.assertEqual(len(self._error_logs(model_name)), 1)
		self.assertEqual(self._instances(model_name), [])


class TestCheckStartConditions(FrappeTestCase):
	def _check(self, *items) -> list:
		return check_start_conditions(json.dumps([{"doctype": d, "condition": c} for d, c in items]))

	def test_a_name_that_is_not_a_field_is_reported(self):
		self.assertEqual(
			self._check(("Comment", 'comment_typ == "Comment"')),
			[{"error": None, "unknown_names": ["comment_typ"]}],
		)

	def test_a_condition_that_does_not_parse_reports_the_syntax_error(self):
		[result] = self._check(("Comment", 'comment_type == "Comment" and'))

		self.assertEqual(result["unknown_names"], [])
		self.assertTrue(result["error"])

	def test_fields_docstatus_builtins_and_bound_names_are_not_reported(self):
		condition = 'docstatus == 0 and len(content or "") > 3 and any(c for c in [comment_type] if c)'

		self.assertEqual(self._check(("Comment", condition)), [{"error": None, "unknown_names": []}])

	def test_a_child_table_or_a_standard_column_is_reported_because_the_trigger_does_not_pass_it(self):
		self.assertEqual(
			self._check(("User", "roles"), ("ToDo", "name and owner")),
			[
				{"error": None, "unknown_names": ["roles"]},
				{"error": None, "unknown_names": ["name", "owner"]},
			],
		)

	def test_an_unknown_doctype_reports_nothing(self):
		self.assertEqual(self._check(("No Such DocType", "anything")), [{"error": None, "unknown_names": []}])

	def test_a_user_without_write_access_to_process_models_is_refused(self):
		email = f"no-maps-{frappe.generate_hash(length=6)}@start-conditions.test"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "No Maps", "send_welcome_email": 0}
		).insert()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(email)

		with self.assertRaises(frappe.PermissionError):
			self._check(("Comment", "True"))
