# Copyright (c) 2026, one-fm and contributors
"""Each start event of a map is matched on its own DocType, event, condition and field filter."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.compiler.start_events import parse_bpmn_root, top_level_start_events
from processa.processa_engine.triggers import _maybe_start_instance

AGENT_EMAIL = "ai_onboarding_officer@agents.processa"

TWO_START_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_TwoStart" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="Start_Chat"
        spiffworkflow:triggerDoctype="Chat Conversation" spiffworkflow:triggerType="After Insert"
        spiffworkflow:triggerFieldName="agent_mode" spiffworkflow:triggerFieldValue="AI Onboarding Officer">
      <bpmn:outgoing>Flow_Chat</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:startEvent id="Start_Comment">
      <bpmn:outgoing>Flow_Comment</bpmn:outgoing>
      <bpmn:conditionalEventDefinition
          spiffworkflow:triggerDoctype="Comment" spiffworkflow:triggerType="After Insert">
        <bpmn:condition>comment_type == "Comment" and "AGENT" in (content or "")</bpmn:condition>
      </bpmn:conditionalEventDefinition>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_Chat" sourceRef="Start_Chat" targetRef="End_Chat" />
    <bpmn:sequenceFlow id="Flow_Comment" sourceRef="Start_Comment" targetRef="End_Comment" />
    <bpmn:endEvent id="End_Chat"><bpmn:incoming>Flow_Chat</bpmn:incoming></bpmn:endEvent>
    <bpmn:endEvent id="End_Comment"><bpmn:incoming>Flow_Comment</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
""".replace("AGENT", AGENT_EMAIL)

SAME_DOC_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_SameDoc" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="Start_First"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert">
      <bpmn:outgoing>Flow_First</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:startEvent id="Start_Second"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert">
      <bpmn:outgoing>Flow_Second</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_First" sourceRef="Start_First" targetRef="End_First" />
    <bpmn:sequenceFlow id="Flow_Second" sourceRef="Start_Second" targetRef="End_Second" />
    <bpmn:endEvent id="End_First"><bpmn:incoming>Flow_First</bpmn:incoming></bpmn:endEvent>
    <bpmn:endEvent id="End_Second"><bpmn:incoming>Flow_Second</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""

SUB_PROCESS_FIRST_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_SubFirst" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:subProcess id="Sub_1">
      <bpmn:incoming>Flow_ToSub</bpmn:incoming>
      <bpmn:outgoing>Flow_FromSub</bpmn:outgoing>
      <bpmn:startEvent id="Sub_Start"
          spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert">
        <bpmn:outgoing>Flow_Sub</bpmn:outgoing>
      </bpmn:startEvent>
      <bpmn:sequenceFlow id="Flow_Sub" sourceRef="Sub_Start" targetRef="Sub_End" />
      <bpmn:endEvent id="Sub_End"><bpmn:incoming>Flow_Sub</bpmn:incoming></bpmn:endEvent>
    </bpmn:subProcess>
    <bpmn:startEvent id="Start_Main"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert">
      <bpmn:outgoing>Flow_ToSub</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_ToSub" sourceRef="Start_Main" targetRef="Sub_1" />
    <bpmn:sequenceFlow id="Flow_FromSub" sourceRef="Sub_1" targetRef="End_Main" />
    <bpmn:endEvent id="End_Main"><bpmn:incoming>Flow_FromSub</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""

TWO_POOL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_TwoPool" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:collaboration id="Collab_1">
    <bpmn:participant id="Part_Other" processRef="Pool_Other" />
    <bpmn:participant id="Part_Compiled" processRef="Pool_Compiled" />
  </bpmn:collaboration>
  <bpmn:process id="Pool_Other" isExecutable="false">
    <bpmn:startEvent id="Start_Other"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert" />
  </bpmn:process>
  <bpmn:process id="Pool_Compiled" isExecutable="true">
    <bpmn:startEvent id="Start_Compiled"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert" />
  </bpmn:process>
</bpmn:definitions>
"""

TWO_START_SUB_PROCESS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_TwoStartSub" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:subProcess id="Sub_1">
      <bpmn:incoming>Flow_ToSub</bpmn:incoming>
      <bpmn:outgoing>Flow_FromSub</bpmn:outgoing>
      <bpmn:startEvent id="Sub_Start"><bpmn:outgoing>Flow_Sub</bpmn:outgoing></bpmn:startEvent>
      <bpmn:sequenceFlow id="Flow_Sub" sourceRef="Sub_Start" targetRef="Sub_End" />
      <bpmn:endEvent id="Sub_End"><bpmn:incoming>Flow_Sub</bpmn:incoming></bpmn:endEvent>
    </bpmn:subProcess>
    <bpmn:startEvent id="Start_Spare"><bpmn:outgoing>Flow_Spare</bpmn:outgoing></bpmn:startEvent>
    <bpmn:startEvent id="Start_Main"
        spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert">
      <bpmn:outgoing>Flow_ToSub</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_ToSub" sourceRef="Start_Main" targetRef="Sub_1" />
    <bpmn:sequenceFlow id="Flow_FromSub" sourceRef="Sub_1" targetRef="End_Main" />
    <bpmn:sequenceFlow id="Flow_Spare" sourceRef="Start_Spare" targetRef="End_Spare" />
    <bpmn:endEvent id="End_Main"><bpmn:incoming>Flow_FromSub</bpmn:incoming></bpmn:endEvent>
    <bpmn:endEvent id="End_Spare"><bpmn:incoming>Flow_Spare</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""

NO_DOCTYPE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    id="Defs_NoDoctype" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="Start_Plain"><bpmn:outgoing>Flow_1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_1" sourceRef="Start_Plain" targetRef="End_1" />
    <bpmn:endEvent id="End_1"><bpmn:incoming>Flow_1</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""


def _deploy(xml: str) -> str:
	from processa.api.deploy import compile_process_model

	suffix = frappe.generate_hash(length=6)
	process_id = f"Process_MultiStart_{suffix}"
	process = frappe.get_doc(
		{
			"doctype": "Process",
			"process_name": f"multi-start-{suffix}",
			"description": "multi start event test",
			"process_owner": "Administrator",
		}
	).insert()
	model = frappe.get_doc(
		{
			"doctype": "BPMN Process Model",
			"title": f"multi-start-model-{suffix}",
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


def _comment(todo_name: str, content: str):
	return frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": "ToDo",
			"reference_name": todo_name,
			"content": content,
		}
	).insert()


class TestMultiStartEvents(FrappeTestCase):
	def setUp(self):
		super().setUp()
		patcher = patch("processa.processa_engine.triggers.start_queued_instance")
		self.start_queued = patcher.start()
		self.addCleanup(patcher.stop)
		self.todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "multi start fixture", "allocated_to": "Administrator"}
		).insert()

	def _instances(self, model_name: str) -> list[dict]:
		return frappe.get_all(
			"BPMN Process Instance",
			filters={"process_model": model_name},
			fields=["context_doctype", "context_docname", "start_event_id"],
		)

	def test_a_comment_that_tags_the_agent_starts_from_its_own_start_event(self):
		model_name = _deploy(TWO_START_XML)

		comment = _comment(self.todo.name, f"Please check this {AGENT_EMAIL}")

		self.assertEqual(
			self._instances(model_name),
			[
				{
					"context_doctype": "Comment",
					"context_docname": comment.name,
					"start_event_id": "Start_Comment",
				}
			],
		)

	def test_a_chat_conversation_starts_from_its_own_start_event(self):
		model_name = _deploy(TWO_START_XML)

		conversation = frappe.get_doc(
			{"doctype": "Chat Conversation", "title": "onboarding", "agent_mode": "AI Onboarding Officer"}
		).insert()

		self.assertEqual(
			self._instances(model_name),
			[
				{
					"context_doctype": "Chat Conversation",
					"context_docname": conversation.name,
					"start_event_id": "Start_Chat",
				}
			],
		)

	def test_the_comment_condition_is_not_evaluated_for_a_chat_conversation(self):
		model_name = _deploy(TWO_START_XML)
		conversation = frappe.get_doc(
			{"doctype": "Chat Conversation", "title": "onboarding", "agent_mode": "AI Onboarding Officer"}
		).insert()
		frappe.db.delete("BPMN Process Instance", {"process_model": model_name})

		with patch("processa.processa_engine.engine.evaluate_condition") as evaluate:
			self.assertTrue(_maybe_start_instance(conversation, model_name, "After Insert"))

		evaluate.assert_not_called()

	def test_a_comment_that_does_not_tag_the_agent_starts_nothing(self):
		model_name = _deploy(TWO_START_XML)

		_comment(self.todo.name, "A plain note")

		self.assertEqual(self._instances(model_name), [])

	def test_an_after_insert_start_event_does_not_fire_on_update(self):
		model_name = _deploy(TWO_START_XML)
		comment = _comment(self.todo.name, "A plain note")
		comment.content = f"Now tagging {AGENT_EMAIL}"

		self.assertFalse(_maybe_start_instance(comment, model_name, "On Update"))
		self.assertEqual(self._instances(model_name), [])

	def test_two_matching_start_events_start_one_instance_from_the_first(self):
		model_name = _deploy(SAME_DOC_XML)

		todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "two starts", "allocated_to": "Administrator"}
		).insert()

		self.assertEqual(
			self._instances(model_name),
			[{"context_doctype": "ToDo", "context_docname": todo.name, "start_event_id": "Start_First"}],
		)

	def test_a_sub_process_start_event_is_never_matched(self):
		model_name = _deploy(SUB_PROCESS_FIRST_XML)

		todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "sub-process first", "allocated_to": "Administrator"}
		).insert()

		self.assertEqual(
			self._instances(model_name),
			[{"context_doctype": "ToDo", "context_docname": todo.name, "start_event_id": "Start_Main"}],
		)

	def test_a_call_without_an_event_checks_the_start_events_of_the_documents_doctype(self):
		model_name = _deploy(TWO_START_XML)
		comment = _comment(self.todo.name, f"Please check this {AGENT_EMAIL}")
		frappe.db.delete("BPMN Process Instance", {"process_model": model_name})

		self.assertTrue(_maybe_start_instance(comment, model_name))
		self.assertEqual(self._instances(model_name)[0]["start_event_id"], "Start_Comment")

	def test_a_call_without_an_event_uses_the_first_trigger_values_when_no_start_event_names_the_doctype(
		self,
	):
		two_start = _deploy(TWO_START_XML)
		plain = _deploy(NO_DOCTYPE_XML)

		# The first field filter in the map is agent_mode, which a ToDo does not have.
		self.assertFalse(_maybe_start_instance(self.todo, two_start))
		self.assertTrue(_maybe_start_instance(self.todo, plain))
		self.assertFalse(self._instances(plain)[0]["start_event_id"])

	def test_start_event_is_a_read_only_field_on_the_instance(self):
		field = frappe.get_meta("BPMN Process Instance").get_field("start_event_id")

		self.assertEqual((field.label, field.read_only), ("Start Event", 1))

	def test_a_start_event_in_a_pool_that_is_not_compiled_is_never_read(self):
		root = parse_bpmn_root(TWO_POOL_XML)

		self.assertEqual(
			[event["id"] for event in top_level_start_events(root, "Pool_Compiled")], ["Start_Compiled"]
		)


class TestRunOnlyTheStartEventThatFired(FrappeTestCase):
	def setUp(self):
		super().setUp()
		from processa.processa_engine import triggers

		self.models = set()
		real_start = triggers.start_queued_instance

		def start_only_this_tests_models(instance_name, run_as_user=None):
			# Other active maps on the site stay Queued, so a fixture document never runs them.
			if frappe.db.get_value("BPMN Process Instance", instance_name, "process_model") in self.models:
				real_start(instance_name, run_as_user=run_as_user)

		patcher = patch(
			"processa.processa_engine.triggers.start_queued_instance",
			side_effect=start_only_this_tests_models,
		)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "run one start fixture", "allocated_to": "Administrator"}
		).insert()

	def _deploy_and_run(self, xml: str) -> str:
		model_name = _deploy(xml)
		self.models.add(model_name)
		return model_name

	def _instance(self, model_name: str):
		name = frappe.get_all("BPMN Process Instance", filters={"process_model": model_name}, pluck="name")[0]
		return frappe.get_doc("BPMN Process Instance", name)

	def _task_states(self, instance) -> dict:
		from processa.processa_engine import engine as bpmn_engine

		wf = bpmn_engine.restore_workflow(json.loads(instance.workflow_state))
		return {task.task_spec.name: bpmn_engine.TaskState.get_name(task.state) for task in wf.get_tasks()}

	def test_a_comment_runs_only_its_own_path_and_completes(self):
		model_name = self._deploy_and_run(TWO_START_XML)

		_comment(self.todo.name, f"Please check this {AGENT_EMAIL}")

		instance = self._instance(model_name)
		states = self._task_states(instance)
		self.assertEqual(instance.status, "Completed")
		self.assertEqual((states["Start_Chat"], states["End_Comment"]), ("CANCELLED", "COMPLETED"))
		self.assertNotIn("End_Chat", states)

	def test_a_chat_conversation_runs_only_its_own_path(self):
		model_name = self._deploy_and_run(TWO_START_XML)

		frappe.get_doc(
			{"doctype": "Chat Conversation", "title": "onboarding", "agent_mode": "AI Onboarding Officer"}
		).insert()

		instance = self._instance(model_name)
		states = self._task_states(instance)
		self.assertEqual(instance.status, "Completed")
		self.assertEqual((states["Start_Comment"], states["End_Chat"]), ("CANCELLED", "COMPLETED"))

	def test_an_instance_without_a_start_event_runs_as_before(self):
		model_name = self._deploy_and_run(NO_DOCTYPE_XML)
		instance = frappe.get_doc({"doctype": "BPMN Process Instance", "process_model": model_name}).insert()

		instance.start(initial_data={})

		instance.reload()
		self.assertEqual((instance.start_event_id, instance.status), (None, "Completed"))

	def test_a_start_event_missing_from_the_spec_errors_the_instance(self):
		from processa.processa_engine.triggers import start_queued_instance

		model_name = self._deploy_and_run(TWO_START_XML)
		instance = frappe.get_doc(
			{
				"doctype": "BPMN Process Instance",
				"process_model": model_name,
				"status": "Queued",
				"start_event_id": "Start_Removed",
			}
		).insert()
		# The failure path commits the Errored state, so this test's rows outlive the rollback.
		self.addCleanup(self._delete_committed, model_name)

		start_queued_instance(instance.name)

		instance.reload()
		self.assertEqual((instance.status, instance.workflow_state), ("Errored", None))
		self.assertTrue(
			frappe.db.exists(
				"Error Log",
				{"error": ["like", f"%Start event Start_Removed is not in process model {model_name}.%"]},
			)
		)

	def test_a_sub_process_start_event_still_runs_when_another_top_level_start_is_cancelled(self):
		model_name = self._deploy_and_run(TWO_START_SUB_PROCESS_XML)

		frappe.get_doc(
			{"doctype": "ToDo", "description": "sub-process first", "allocated_to": "Administrator"}
		).insert()

		instance = self._instance(model_name)
		states = self._task_states(instance)
		self.assertEqual((instance.start_event_id, instance.status), ("Start_Main", "Completed"))
		self.assertEqual(
			(states["Start_Spare"], states["Sub_Start"], states["Sub_End"], states["End_Main"]),
			("CANCELLED", "COMPLETED", "COMPLETED", "COMPLETED"),
		)
		self.assertNotIn("End_Spare", states)

	def _delete_committed(self, model_name: str):
		process_name = frappe.db.get_value("BPMN Process Model", model_name, "process_name")
		docs = [
			("BPMN Process Instance", name)
			for name in frappe.get_all(
				"BPMN Process Instance", filters={"process_model": model_name}, pluck="name"
			)
		]
		docs += [("BPMN Process Model", model_name), ("Process", process_name)]
		for doctype, name in docs:
			frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)  # test cleanup
		frappe.db.commit()
