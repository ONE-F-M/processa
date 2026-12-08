# Copyright (c) 2026, one-fm and contributors
"""A Send Message service task delivers a named message, with data, to the running process of another document."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model
from processa.processa_engine import engine
from processa.processa_engine.runtime.messages import deliver_kept_message

MESSAGE = "Test_Message"
GATE = "Test_Gate"
ROWS = json.dumps(
	[{"key": "user_text", "value": "{{ user_text }}"}, {"key": "sender", "value": "{{ sender }}"}]
)

SENDER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
    id="Defs_Sender" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="Send" />
    <bpmn:serviceTask id="Send" name="Send"
        spiffworkflow:serviceType="send_message"
        spiffworkflow:messageName="MESSAGE_NAME"
        spiffworkflow:messageTargetDoctype="Note"
        spiffworkflow:messageTargetName="{{ conversation }}"
        spiffworkflow:messagePayloadRows="ROWS">
      <bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing>
    </bpmn:serviceTask>
    <bpmn:sequenceFlow id="f2" sourceRef="Send" targetRef="e" />
    <bpmn:endEvent id="e"><bpmn:incoming>f2</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""

TARGET_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    id="Defs_Target" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:message id="Msg_test" name="{MESSAGE}" />
  <bpmn:message id="Msg_gate" name="{GATE}" />
  <bpmn:process id="PROCESS_ID" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="wait" />
    <bpmn:intermediateCatchEvent id="wait" name="Wait for the message">
      <bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_test" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f2" sourceRef="wait" targetRef="gate" />
    <bpmn:intermediateCatchEvent id="gate" name="Gate">
      <bpmn:incoming>f2</bpmn:incoming><bpmn:outgoing>f3</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_gate" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f3" sourceRef="gate" targetRef="e" />
    <bpmn:endEvent id="e"><bpmn:incoming>f3</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>
"""


class TestSendMessageTask(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.created = []
		self.started = frappe.utils.now()
		# A failed send commits the sender's Errored state, so every row this test makes is removed by hand.
		self.addCleanup(self._delete_created)
		self.note = self._track(frappe.get_doc({"doctype": "Note", "title": "send message target"}).insert())
		self.target_model, _ = self._deploy(TARGET_XML)
		self.jobs = []
		patcher = patch.object(
			frappe, "enqueue", side_effect=lambda method, **kwargs: self.jobs.append(kwargs)
		)
		patcher.start()
		self.addCleanup(patcher.stop)

	def _track(self, doc):
		# Newest first, so instances go before their model and a model before its Process.
		self.created.insert(0, (doc.doctype, doc.name))
		return doc

	def _deploy(self, xml: str, message: str = MESSAGE) -> tuple:
		suffix = frappe.generate_hash(length=6)
		process_id = f"Process_SendMessage_{suffix}"
		process = self._track(
			frappe.get_doc(
				{
					"doctype": "Process",
					"process_name": f"send-message-{suffix}",
					"description": "send message task test",
					"process_owner": "Administrator",
				}
			).insert()
		)
		model = frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"title": f"send-message-model-{suffix}",
				"process_id": process_id,
				"version": 1,
				"process_name": process.name,
				"bpmn_xml": xml.replace("PROCESS_ID", process_id)
				.replace("MESSAGE_NAME", message)
				.replace("ROWS", ROWS.replace('"', "&quot;")),
			}
		)
		model.flags.skip_editability_check = True
		self._track(model.insert())
		result = compile_process_model(model.name)
		model.db_set("is_active", 1)
		return model.name, result

	def _instance(self, model_name: str, status: str = "Active", context: tuple = (None, None)):
		instance = self._track(
			frappe.get_doc(
				{
					"doctype": "BPMN Process Instance",
					"process_model": model_name,
					"status": status,
					"context_doctype": context[0],
					"context_docname": context[1],
				}
			).insert()
		)
		if status == "Active":
			instance.start(initial_data={})
		return instance

	def _target(self, status: str = "Active"):
		return self._instance(self.target_model, status, ("Note", self.note.name))

	def _run_jobs(self):
		"""Run the queued deliveries, as the worker does once the sender has committed."""
		jobs, self.jobs = self.jobs, []
		for job in jobs:
			deliver_kept_message(**{key: job[key] for key in ("instance_name", "message_name", "payload")})

	def _send(self, conversation: str, message: str = MESSAGE, xml: str = SENDER_XML):
		sender_model, _ = self._deploy(xml, message)
		sender = self._instance(sender_model, status="Queued")
		sender.start(initial_data={"conversation": conversation, "user_text": "hello", "sender": "a@b.c"})
		sender.reload()
		return sender

	def _waiting(self, instance) -> dict:
		instance.reload()
		wf = engine.restore_workflow(workflow_state=json.loads(instance.workflow_state))
		return {t.task_spec.bpmn_id: t.data for t in wf.get_tasks(state=engine.TaskState.WAITING)}

	def _error_logged(self, text: str) -> bool:
		return bool(
			frappe.db.exists("Error Log", {"error": ["like", f"%{text}%"], "creation": [">=", self.started]})
		)

	def _delete_created(self):
		frappe.db.rollback()
		for doctype, name in self.created:
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)  # test cleanup
		frappe.db.delete(
			"Error Log", {"error": ["like", "%Send Message Send:%"], "creation": [">=", self.started]}
		)
		# The sender's failure path commits, so the cleanup must commit too.
		# nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit
		frappe.db.commit()

	def test_a_waiting_target_receives_the_message_with_its_data_and_the_sender_completes(self):
		target = self._target()

		sender = self._send(self.note.name)

		self.assertEqual(sender.status, "Completed")
		waiting = self._waiting(target)
		self.assertEqual(list(waiting), ["gate"])
		self.assertEqual((waiting["gate"]["user_text"], waiting["gate"]["sender"]), ("hello", "a@b.c"))

	def test_a_busy_target_keeps_the_message_and_the_sender_completes(self):
		target = self._target()
		target.receive_message(MESSAGE, {"user_text": "first"})

		sender = self._send(self.note.name)
		self._run_jobs()

		self.assertEqual(sender.status, "Completed")
		target.reload()
		kept = json.loads(target.buffered_messages)
		self.assertEqual(
			[(m["name"], m["payload"]) for m in kept], [(MESSAGE, {"user_text": "hello", "sender": "a@b.c"})]
		)

	def test_a_queued_target_is_started_and_then_receives_the_message(self):
		target = self._target(status="Queued")

		self._send(self.note.name)

		target.reload()
		self.assertEqual(target.status, "Active")
		self.assertEqual(list(self._waiting(target)), ["gate"])

	def test_an_empty_target_name_errors_the_sender(self):
		with self.assertRaises(frappe.ValidationError):
			self._send("")

		self.assertTrue(self._error_logged("Send Message Send: the target name is empty."))

	def test_no_running_process_on_the_target_errors_the_sender(self):
		with self.assertRaises(frappe.ValidationError):
			self._send(self.note.name)

		self.assertTrue(
			self._error_logged(f"Send Message Send: no running process for Note {self.note.name}.")
		)

	def test_deploy_refuses_a_send_message_task_without_a_message(self):
		with self.assertRaises(frappe.ValidationError) as refused:
			self._deploy(SENDER_XML, message="")

		self.assertIn(
			"Send Message Send: set Message, Target DocType and Target Name.", str(refused.exception)
		)

	def test_deploy_refuses_a_send_message_task_without_a_target_name(self):
		with self.assertRaises(frappe.ValidationError) as refused:
			self._deploy(SENDER_XML.replace("{{ conversation }}", ""))

		self.assertIn(
			"Send Message Send: set Message, Target DocType and Target Name.", str(refused.exception)
		)

	def test_a_running_process_whose_map_does_not_wait_for_the_message_is_skipped(self):
		other_model, _ = self._deploy(TARGET_XML.replace(MESSAGE, "Other_Message"))
		self._instance(other_model, "Active", ("Note", self.note.name))
		target = self._target(status="Queued")

		self._send(self.note.name)

		target.reload()
		self.assertEqual(list(self._waiting(target)), ["gate"])

	def test_a_delivery_hands_the_outer_run_its_ad_hoc_hooks_back(self):
		target = self._target()
		outer = (object(), object())
		engine.adhoc.adhoc_next_task_decider, engine.adhoc.adhoc_task_activated_logger = outer
		try:
			target.receive_message(MESSAGE, {"user_text": "x"})

			hooks = (engine.adhoc.adhoc_next_task_decider, engine.adhoc.adhoc_task_activated_logger)
			self.assertEqual(hooks, outer)
		finally:
			engine.adhoc.adhoc_next_task_decider = engine.adhoc.adhoc_task_activated_logger = None

	def test_data_rows_that_are_not_json_name_the_task(self):
		self._target()

		with self.assertRaises(frappe.ValidationError):
			self._send(self.note.name, xml=SENDER_XML.replace("ROWS", "not json"))

		self.assertTrue(self._error_logged("Send Message Send: the data rows are not valid JSON."))

	def test_deploy_warns_when_no_active_process_waits_for_the_message(self):
		_, waited_for = self._deploy(SENDER_XML)
		_, nobody_waits = self._deploy(SENDER_XML, message="Nobody_Waits_For_This")

		def send_message_warnings(result):
			return [w["detail"] for w in result.get("warnings", []) if w["detail"].startswith("Send Message")]

		self.assertEqual(send_message_warnings(waited_for), [])
		self.assertEqual(
			send_message_warnings(nobody_waits),
			["Send Message Send: no active process waits for Nobody_Waits_For_This."],
		)

	def test_the_sender_logs_the_message_it_sent(self):
		self._target()

		sender = self._send(self.note.name)

		log = frappe.get_all(
			"BPMN Activity Log",
			filters={"instance": sender.name, "action": "Message Sent"},
			fields=["task_name", "data"],
		)
		self.assertEqual(
			[row.task_name for row in log], [f"Message sent: {MESSAGE} to Note {self.note.name}"]
		)
		self.assertEqual(json.loads(log[0].data), {"user_text": "hello", "sender": "a@b.c"})
