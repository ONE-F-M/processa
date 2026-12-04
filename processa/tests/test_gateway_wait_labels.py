# Copyright (c) 2026, one-fm and contributors
"""An instance parked at an event-based gateway names what it waits for in the current step and the legacy replay."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_replay import wait_ids
from processa.processa_engine.instances.listing import _derive_current_step
from processa.tests.test_migrate_spiff_states_to_3_2 import _compile_models, _instance, _model_name, _workflow

PLAIN_MAP = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d_plain" targetNamespace="t">
  <bpmn:message id="m_opened" name="Plain_Opened_Action" />
  <bpmn:process id="spiff_plain_catch" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:intermediateCatchEvent id="opened" name="Opened"><bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_opened" /></bpmn:intermediateCatchEvent>
    <bpmn:endEvent id="e"><bpmn:incoming>f2</bpmn:incoming></bpmn:endEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="opened" />
    <bpmn:sequenceFlow id="f2" sourceRef="opened" targetRef="e" />
  </bpmn:process>
</bpmn:definitions>"""


def _compile_plain_model() -> None:
	name = _model_name("spiff_plain_catch")
	if frappe.db.exists("BPMN Process Model", name):
		frappe.delete_doc("BPMN Process Model", name, force=True, ignore_permissions=True)  # old fixture
	model = frappe.new_doc("BPMN Process Model")
	model.name = name
	model.title = name
	model.process_id = "spiff_plain_catch"
	model.bpmn_xml = PLAIN_MAP
	model.version = 1
	model.insert(ignore_permissions=True)  # fixture model the test compiles
	compile_process_model(name)


class TestGatewayWaitLabels(FrappeTestCase):
	def setUp(self):
		_compile_models()
		_compile_plain_model()

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_an_unnamed_gateway_is_labelled_with_its_catch_events(self):
		inst = _instance("spiff_todo_gate")
		self.assertEqual(_derive_current_step(inst.workflow_state), "ToDo is Updated, ToDo is Deleted")

	def test_a_named_gateway_keeps_its_own_name(self):
		inst = _instance("spiff_chat_loop")
		self.assertEqual(_derive_current_step(inst.workflow_state), "Waiting for User Message")

	def test_a_plain_catch_event_is_labelled_as_before(self):
		inst = _instance("spiff_plain_catch")
		self.assertEqual(_derive_current_step(inst.workflow_state), "Opened")

	def test_wait_ids_include_a_waiting_gateway_and_its_catch_events(self):
		wf = _workflow(_instance("spiff_todo_gate"))
		self.assertEqual(wait_ids(wf), {"gate", "updated", "deleted"})
