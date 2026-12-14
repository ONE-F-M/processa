# Copyright (c) 2026, one-fm and contributors
"""A run with no context document inside a background job queues the starts of the documents it creates."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model
from processa.processa_engine import triggers
from processa.processa_engine.runtime import start as runtime_start

test_ignore = ["BPMN Process Model"]

NOTE_START_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_NoteStart" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="StartEvent_1" START_ATTRIBUTES>
      <bpmn:outgoing>Flow_1</bpmn:outgoing>
    </bpmn:startEvent>
    <bpmn:sequenceFlow id="Flow_1" sourceRef="StartEvent_1" targetRef="do_work" />
    <bpmn:scriptTask id="do_work" name="Do work">
      <bpmn:incoming>Flow_1</bpmn:incoming>
      <bpmn:outgoing>Flow_2</bpmn:outgoing>
      <bpmn:script>note_seen = True</bpmn:script>
    </bpmn:scriptTask>
    <bpmn:sequenceFlow id="Flow_2" sourceRef="do_work" targetRef="EndEvent_1" />
    <bpmn:endEvent id="EndEvent_1"><bpmn:incoming>Flow_2</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""
ON_NOTE_INSERT = 'spiffworkflow:triggerDoctype="Note" spiffworkflow:triggerType="After Insert"'


class TestSchedulerRunQueuesDocumentStarts(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.flags.pop, "bpmn_queue_document_starts", None)

	def _deploy(self, start_attributes: str = ON_NOTE_INSERT):
		suffix = frappe.generate_hash(length=6)
		process = frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": f"Queued start {suffix}",
				"description": "Test",
				"process_owner": "Administrator",
			}
		).insert()
		process_id = f"queued_start_{suffix}"
		model = frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"title": f"queued-start-model-{suffix}",
				"process_id": process_id,
				"version": 1,
				"process_name": process.name,
				"bpmn_xml": NOTE_START_XML.replace("PROCESS_ID", process_id).replace(
					"START_ATTRIBUTES", start_attributes
				),
			}
		)
		model.flags.skip_editability_check = True
		model.insert()
		compile_process_model(model.name)
		model.reload()
		model.db_set("is_active", 1)
		return model.name

	def _note(self):
		return frappe.get_doc(
			{"doctype": "Note", "title": f"Queued start {frappe.generate_hash(length=8)}"}
		).insert()

	def _instance(self, model_name: str, note_name: str):
		return frappe.db.get_value(
			"BPMN Process Instance",
			{"process_model": model_name, "context_docname": note_name},
			["name", "status"],
			as_dict=True,
		)

	def test_a_document_saved_in_a_request_starts_its_map_at_once(self):
		model_name = self._deploy()

		with patch.object(triggers.frappe, "enqueue") as enqueue:
			note = self._note()

		self.assertEqual(self._instance(model_name, note.name).status, "Completed")
		self.assertFalse([call for call in enqueue.call_args_list if "run_queued_start" in str(call)])

	def test_a_document_created_by_a_scheduler_run_gets_a_queued_start(self):
		model_name = self._deploy()
		frappe.flags.bpmn_queue_document_starts = True

		with patch.object(triggers.frappe, "enqueue") as enqueue:
			note = self._note()

		instance = self._instance(model_name, note.name)
		self.assertEqual(instance.status, "Queued")
		# Other active maps on the site may start on Note too, so only this instance's call is checked.
		enqueue.assert_any_call(
			"processa.processa_engine.triggers.run_queued_start",
			enqueue_after_commit=True,
			job_id=f"bpmn-queued-start-{instance.name}",
			deduplicate=True,
			instance_name=instance.name,
			run_as_user="Administrator",
		)

		triggers.run_queued_start(instance.name, run_as_user="Administrator")

		self.assertEqual(self._instance(model_name, note.name).status, "Completed")

	def test_the_queued_start_of_a_deleted_instance_does_nothing(self):
		triggers.run_queued_start("no-such-instance")

	def _queue_flag_during_start(self, context_doctype: str, job) -> bool:
		model_name = self._deploy(
			'spiffworkflow:triggerDoctype="ToDo" spiffworkflow:triggerType="After Insert"'
		)
		instance = frappe.new_doc("BPMN Process Instance")
		instance.process_model = model_name
		instance.context_doctype = context_doctype
		instance.status = "Active"
		instance.insert()
		seen = []

		def record_flag(*args, **kwargs):
			seen.append(bool(frappe.flags.bpmn_queue_document_starts))

		with (
			patch.object(runtime_start, "run_engine", side_effect=record_flag),
			patch.object(frappe.local, "job", job, create=True),
		):
			instance.start()
		self.assertFalse(frappe.flags.bpmn_queue_document_starts)
		return seen[0]

	def test_only_a_run_without_a_document_inside_a_job_queues_starts(self):
		in_a_job = frappe._dict(method="scheduler")

		self.assertTrue(self._queue_flag_during_start("", in_a_job))
		self.assertFalse(self._queue_flag_during_start("", None))
		self.assertFalse(self._queue_flag_during_start("Note", in_a_job))
