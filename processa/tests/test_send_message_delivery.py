# Copyright (c) 2026, one-fm and contributors
"""send_message delivers through SpiffWorkflow 3.2.0's own gateway handling."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import engine
from processa.tests.test_migrate_spiff_states_to_3_2 import (
	_compile_models,
	_instance,
	_names,
	_turns,
	_workflow,
)


class TestSendMessageDelivery(FrappeTestCase):
	def setUp(self):
		_compile_models()

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_a_parked_chat_runs_the_reply_once_and_parks_again(self):
		inst = _instance("spiff_chat_loop")

		inst.receive_message("ChatConversation_Message_Action")

		wf = _workflow(inst)
		saved = [t for t in wf.get_tasks(state=engine.TaskState.COMPLETED) if t.task_spec.bpmn_id == "save"]
		self.assertEqual(len(saved), 1)
		self.assertEqual(_turns(wf), 1)
		self.assertEqual(_names(wf, engine.TaskState.WAITING), ["Waiting for User Message"])

	def test_a_message_nothing_waits_for_returns_false_and_leaves_the_instance_unchanged(self):
		wf = _workflow(_instance("spiff_todo_gate"))
		before = engine.serialize_workflow(wf)

		self.assertFalse(engine.send_message(wf, "ToDo_Unknown_Action"))
		self.assertEqual(engine.serialize_workflow(wf), before)
