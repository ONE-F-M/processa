# Copyright (c) 2026, one-fm and contributors
"""A GitHub message that arrives before its wait starts is kept and delivered when the wait does."""

from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model
from SpiffWorkflow.util.task import TaskState

from processa.processa_engine import engine
from processa.processa_engine.runtime.common import load_json
from processa.processa_engine.runtime.engine_loop import BUFFERED_MESSAGES_KEPT
from processa.processa_engine.runtime.messages import deliver_kept_message

GATE = "wi_buffer_gate"
OPENED = "github:pull_request:opened"
CLOSED = "github:pull_request:closed"
LATER = "wi_buffer_later"
PROCESS_ID = "wi_buffer_process"
MODEL = "WI Buffered Messages"

MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
                  xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"
                  id="Defs_{PROCESS_ID}" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:message id="Msg_gate" name="{GATE}" />
  <bpmn:message id="Msg_opened" name="{OPENED}" />
  <bpmn:message id="Msg_later" name="{LATER}" />
  <bpmn:process id="{PROCESS_ID}" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="gate" />
    <bpmn:intermediateCatchEvent id="gate" name="Gate">
      <bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_gate" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f2" sourceRef="gate" targetRef="opened" />
    <bpmn:intermediateCatchEvent id="opened" name="Opened">
      <bpmn:incoming>f2</bpmn:incoming><bpmn:outgoing>f3</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_opened" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f3" sourceRef="opened" targetRef="later" />
    <bpmn:intermediateCatchEvent id="later" name="Later">
      <bpmn:incoming>f3</bpmn:incoming><bpmn:outgoing>f4</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_later" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f4" sourceRef="later" targetRef="e" />
    <bpmn:endEvent id="e"><bpmn:incoming>f4</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>"""


class TestBufferedMessages(FrappeTestCase):
	def setUp(self):
		self._instances: list[str] = []
		if frappe.db.exists("BPMN Process Model", MODEL):
			frappe.delete_doc("BPMN Process Model", MODEL, force=1, ignore_permissions=True)
		model = frappe.new_doc("BPMN Process Model")
		model.name = MODEL
		model.title = MODEL
		model.process_id = PROCESS_ID
		model.bpmn_xml = MAP
		model.version = 1
		model.flags.ignore_permissions = True
		model.insert(ignore_permissions=True)
		compile_process_model(model.name)

	def tearDown(self):
		for name in self._instances:
			if frappe.db.exists("BPMN Process Instance", name):
				frappe.delete_doc("BPMN Process Instance", name, force=True, ignore_permissions=True)
		if frappe.db.exists("BPMN Process Model", MODEL):
			frappe.delete_doc("BPMN Process Model", MODEL, force=True, ignore_permissions=True)
		frappe.db.rollback()
		super().tearDown()

	def _instance(self, docname="WI-BUFFER-1"):
		inst = frappe.new_doc("BPMN Process Instance")
		inst.process_model = MODEL
		inst.context_doctype = "Process Implementation"
		inst.context_docname = docname
		inst.flags.ignore_links = True
		inst.insert(ignore_permissions=True)
		inst.start()
		inst.reload()
		self._instances.append(inst.name)
		return inst

	def _waiting_on(self, inst):
		inst.reload()
		wf = engine.restore_workflow(
			workflow_state=load_json(inst.workflow_state),
			context_doctype=inst.context_doctype,
			context_docname=inst.context_docname,
		)
		return sorted(t.task_spec.bpmn_name for t in wf.get_tasks(state=TaskState.WAITING) if t.task_spec.bpmn_name)

	def _buffered(self, inst):
		inst.reload()
		return json.loads(inst.buffered_messages) if inst.buffered_messages else []

	def test_an_early_message_is_delivered_when_its_wait_starts(self):
		inst = self._instance()

		inst.receive_message(OPENED, {"pr_url": "https://github.com/o/r/pull/1"})
		self.assertEqual([m["name"] for m in self._buffered(inst)], [OPENED])
		self.assertEqual(self._waiting_on(inst), ["Gate"])

		inst.receive_message(GATE)

		self.assertEqual(self._waiting_on(inst), ["Later"])
		self.assertEqual(self._buffered(inst), [])

	def test_a_message_that_arrives_while_the_wait_is_open_still_works(self):
		inst = self._instance()
		inst.receive_message(GATE)
		self.assertEqual(self._waiting_on(inst), ["Opened"])

		inst.reload()
		inst.receive_message(OPENED, {"pr_url": "https://github.com/o/r/pull/2"})

		self.assertEqual(self._waiting_on(inst), ["Later"])
		self.assertEqual(self._buffered(inst), [])

	def test_an_expired_message_is_not_delivered_and_is_cleared(self):
		inst = self._instance()
		inst.receive_message(OPENED, {"pr_url": "https://github.com/o/r/pull/3"})
		old = frappe.utils.add_to_date(frappe.utils.now(), hours=-25)
		inst.db_set("buffered_messages", json.dumps([{**self._buffered(inst)[0], "received_at": old}]))

		inst.reload()
		inst.receive_message(GATE)

		self.assertEqual(self._waiting_on(inst), ["Opened"])
		self.assertEqual(self._buffered(inst), [])

	def test_a_message_outside_the_buffered_names_is_dropped_as_before(self):
		inst = self._instance()
		inst.receive_message(LATER)
		self.assertEqual(self._buffered(inst), [])

	def test_a_buffered_name_the_diagram_never_waits_for_is_dropped(self):
		inst = self._instance()
		inst.receive_message(CLOSED, {"pr_url": "x"})
		self.assertEqual(self._buffered(inst), [])

	def test_an_identical_message_is_kept_once_and_a_different_one_beside_it(self):
		inst = self._instance()
		inst.receive_message(OPENED, {"pr_url": "a"})
		inst.reload()
		inst.receive_message(OPENED, {"pr_url": "a"})
		inst.reload()
		inst.receive_message(OPENED, {"pr_url": "b"})
		self.assertEqual([m["payload"]["pr_url"] for m in self._buffered(inst)], ["a", "b"])

	def test_only_the_newest_messages_are_kept(self):
		inst = self._instance()
		for number in range(BUFFERED_MESSAGES_KEPT + 3):
			inst.reload()
			inst.receive_message(OPENED, {"pr_url": str(number)})
		kept = [m["payload"]["pr_url"] for m in self._buffered(inst)]
		self.assertEqual(len(kept), BUFFERED_MESSAGES_KEPT)
		self.assertEqual(kept[-1], str(BUFFERED_MESSAGES_KEPT + 2))

	def test_a_message_for_one_instance_never_reaches_another(self):
		first = self._instance("WI-BUFFER-A")
		second = self._instance("WI-BUFFER-B")

		first.receive_message(OPENED, {"pr_url": "https://github.com/o/r/pull/9"})
		second.receive_message(GATE)

		self.assertEqual(self._waiting_on(second), ["Opened"])
		self.assertEqual(len(self._buffered(first)), 1)


class TestDeclaresMessage(FrappeTestCase):
	def setUp(self):
		spec, subprocess_specs = engine.parse_bpmn(MAP, PROCESS_ID)
		self.wf = engine.create_workflow(spec, subprocess_specs)

	def test_a_message_a_catch_event_waits_for_is_declared(self):
		self.assertTrue(engine.declares_message(self.wf, OPENED))
		self.assertTrue(engine.declares_message(self.wf, GATE))

	def test_a_message_nothing_waits_for_is_not(self):
		self.assertFalse(engine.declares_message(self.wf, CLOSED))
		self.assertFalse(engine.declares_message(self.wf, ""))


CHAT = "ChatConversation_Message_Action"
TURN_DONE = "wi_turn_done"
UNDECLARED = "wi_never_declared"
LOOP_PROCESS_ID = "wi_buffer_loop_process"
LOOP_MODEL = "WI Buffered Chat Loop"

LOOP_MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
                  id="Defs_{LOOP_PROCESS_ID}" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:message id="Msg_chat" name="{CHAT}" />
  <bpmn:message id="Msg_turn" name="{TURN_DONE}" />
  <bpmn:process id="{LOOP_PROCESS_ID}" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="join" />
    <bpmn:exclusiveGateway id="join">
      <bpmn:incoming>f1</bpmn:incoming><bpmn:incoming>f4</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing>
    </bpmn:exclusiveGateway>
    <bpmn:sequenceFlow id="f2" sourceRef="join" targetRef="wait" />
    <bpmn:intermediateCatchEvent id="wait" name="Waiting for a message">
      <bpmn:incoming>f2</bpmn:incoming><bpmn:outgoing>f3</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_chat" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f3" sourceRef="wait" targetRef="turn" />
    <bpmn:intermediateCatchEvent id="turn" name="Turn">
      <bpmn:incoming>f3</bpmn:incoming><bpmn:outgoing>f4</bpmn:outgoing>
      <bpmn:messageEventDefinition messageRef="Msg_turn" />
    </bpmn:intermediateCatchEvent>
    <bpmn:sequenceFlow id="f4" sourceRef="turn" targetRef="join" />
  </bpmn:process>
</bpmn:definitions>"""


class TestCallerAskedBuffering(FrappeTestCase):
	"""A message the caller asks to keep waits for a busy instance until it waits for that message again."""

	def setUp(self):
		model = frappe.new_doc("BPMN Process Model")
		model.name = LOOP_MODEL
		model.title = LOOP_MODEL
		model.process_id = LOOP_PROCESS_ID
		model.bpmn_xml = LOOP_MAP
		model.version = 1
		model.insert(ignore_permissions=True)  # test fixture
		compile_process_model(model.name)
		self.jobs = []
		patcher = patch.object(frappe, "enqueue", side_effect=lambda method, **kwargs: self.jobs.append(kwargs))
		patcher.start()
		self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.db.rollback()

	def _run_jobs(self):
		"""Run the queued deliveries, as the worker does once the caller has committed."""
		jobs, self.jobs = self.jobs, []
		for job in jobs:
			kwargs = {key: job[key] for key in ("instance_name", "message_name", "payload", "run_as_user")}
			deliver_kept_message(**kwargs)

	def _waiting_on(self, inst):
		inst.reload()
		wf = engine.restore_workflow(workflow_state=load_json(inst.workflow_state))
		waiting = wf.get_tasks(state=TaskState.WAITING)
		return sorted(t.task_spec.bpmn_name for t in waiting if t.task_spec.bpmn_name)

	def _buffered(self, inst):
		inst.reload()
		return json.loads(inst.buffered_messages) if inst.buffered_messages else []

	def _busy_instance(self):
		inst = frappe.new_doc("BPMN Process Instance")
		inst.process_model = LOOP_MODEL
		inst.context_doctype = "Process Implementation"
		inst.context_docname = "WI-BUFFER-CHAT"
		inst.flags.ignore_links = True
		inst.insert(ignore_permissions=True)  # test fixture
		inst.start()
		inst.reload()
		inst.receive_message(CHAT, {"user_text": "first"})
		inst.reload()
		self.assertEqual(self._waiting_on(inst), ["Turn"])
		return inst

	def _user_text(self, inst):
		inst.reload()
		wf = engine.restore_workflow(workflow_state=load_json(inst.workflow_state))
		return [t.data.get("user_text") for t in wf.get_tasks(state=TaskState.WAITING)]

	def test_a_message_for_a_busy_instance_is_kept_when_the_caller_asks(self):
		inst = self._busy_instance()

		inst.receive_message(CHAT, payload={"user_text": "second"}, buffer=True)
		self.assertEqual((inst.flags.bpmn_message_buffered, inst.flags.bpmn_message_caught), (True, False))
		self._run_jobs()

		self.assertEqual([m["payload"] for m in self._buffered(inst)], [{"user_text": "second"}])

	def test_the_kept_message_runs_a_second_turn_when_the_instance_waits_again(self):
		inst = self._busy_instance()
		inst.receive_message(CHAT, payload={"user_text": "second"}, buffer=True)
		self._run_jobs()

		inst.reload()
		inst.receive_message(TURN_DONE)

		self.assertEqual(self._waiting_on(inst), ["Turn"])
		self.assertEqual(self._user_text(inst), ["second"])
		self.assertEqual(self._buffered(inst), [])

	def test_a_message_the_diagram_does_not_declare_is_not_kept(self):
		inst = self._busy_instance()

		inst.receive_message(UNDECLARED, payload={"user_text": "x"}, buffer=True)

		self.assertEqual(self._buffered(inst), [])
		self.assertFalse(inst.flags.bpmn_message_buffered)

	def test_without_buffer_a_chat_message_is_not_kept_as_before(self):
		inst = self._busy_instance()

		inst.receive_message(CHAT, payload={"user_text": "second"})

		self.assertEqual(self._buffered(inst), [])
		self.assertFalse(inst.flags.bpmn_message_buffered)

	def test_the_same_message_sent_twice_runs_one_turn(self):
		inst = self._busy_instance()
		for _ in range(2):
			inst.reload()
			inst.receive_message(CHAT, payload={"user_text": "second"}, buffer=True)
		self._run_jobs()

		inst.reload()
		inst.receive_message(TURN_DONE)
		inst.reload()
		inst.receive_message(TURN_DONE)

		self.assertEqual(self._waiting_on(inst), ["Waiting for a message"])

	def test_a_kept_message_older_than_a_day_is_not_delivered(self):
		inst = self._busy_instance()
		inst.receive_message(CHAT, payload={"user_text": "second"}, buffer=True)
		self._run_jobs()
		old = frappe.utils.add_to_date(frappe.utils.now(), hours=-25)
		inst.db_set("buffered_messages", json.dumps([{**self._buffered(inst)[0], "received_at": old}]))

		inst.reload()
		inst.receive_message(TURN_DONE)

		self.assertEqual(self._waiting_on(inst), ["Waiting for a message"])
		self.assertEqual(self._buffered(inst), [])

	def test_a_message_kept_by_another_request_while_the_turn_runs_is_delivered_when_it_ends(self):
		inst = self._busy_instance()
		other_request = frappe.get_doc("BPMN Process Instance", inst.name)

		other_request.receive_message(CHAT, payload={"user_text": "second"}, buffer=True)
		self.assertEqual(self._buffered(inst), [])

		inst.receive_message(TURN_DONE)
		self._run_jobs()

		self.assertEqual(self._waiting_on(inst), ["Turn"])
		self.assertEqual(self._user_text(inst), ["second"])
		self.assertEqual(self._buffered(inst), [])
