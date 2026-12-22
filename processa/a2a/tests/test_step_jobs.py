# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""A step is delegated as a background job in a conversation linked to the ProsAlly chat."""

from __future__ import annotations

from unittest.mock import patch

import frappe
from rq.timeouts import JobTimeoutException

from processa.a2a import step_jobs
from processa.a2a.tests.test_a2a_local import LocalDelegationCase
from processa.a2a.tests.test_delegated_turn_context import no_map_starts
from processa.ai_agent_conversations.chat_persistence import create_conversation
from processa.processa_engine.agent_runtime.job_limits import AI_AGENT_QUEUE

OWNER = "zz-step-owner@example.com"
STEP_ONE = {"element_id": "Task_1", "element_name": "Check visit"}
STEP_TWO = {"element_id": "Task_2", "element_name": "Log visit"}


def make_owner():
	if not frappe.db.exists("User", OWNER):
		frappe.get_doc(
			{"doctype": "User", "email": OWNER, "first_name": "Step Owner", "send_welcome_email": 0}
		).insert(ignore_permissions=True)  # test fixture, no role under test
	return OWNER


def echo_turn(agent_id, text, conversation=None, context=None):
	return {"response": "done", "conversation": conversation, "seen_user": frappe.session.user}


class TestStepJobs(LocalDelegationCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(no_map_starts())
		self.addCleanup(frappe.set_user, "Administrator")
		self.parent = create_conversation("ProsAlly", "Draw it", make_owner(), commit=False)
		frappe.db.set_value("Chat Conversation", self.parent, "owner", OWNER)

	def queue(self, step=STEP_ONE):
		with patch("processa.a2a.step_jobs.frappe.enqueue") as enqueue:
			task = step_jobs.delegate_step(
				self.parent, self.worker.name, step, "write it", delegating_agent=self.orchestrator.name
			)
		return task, enqueue

	def run_job(self, task, turn=echo_turn):
		with patch("processa.api.a2a.invoke_agent", side_effect=turn):
			step_jobs.run_step_delegation(task.name, OWNER)
		task.reload()
		return task

	def test_the_task_comes_back_at_once_and_one_job_is_queued(self):
		with patch("processa.api.a2a.invoke_agent") as invoke:
			task, enqueue = self.queue()
		invoke.assert_not_called()
		self.assertEqual(task.state, "submitted")
		enqueue.assert_called_once()
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(kwargs["queue"], "bpmn_ai_prosally")
		self.assertEqual(kwargs["timeout"], 600)
		self.assertEqual((kwargs["task"], kwargs["run_as"]), (task.name, OWNER))

	def test_the_job_is_not_queued_where_the_agent_turn_it_waits_for_runs(self):
		_task, enqueue = self.queue()
		self.assertNotEqual(enqueue.call_args.kwargs["queue"], AI_AGENT_QUEUE)

	def test_the_job_runs_as_the_person_who_owns_the_conversation(self):
		task, _enqueue = self.queue()
		seen = []
		self.run_job(task, lambda *a, **k: seen.append(frappe.session.user) or echo_turn(*a, **k))
		self.assertEqual(seen, [OWNER])

	def test_a_job_that_reaches_the_limit_ends_the_task_as_failed(self):
		task, _enqueue = self.queue()
		task = self.run_job(task, JobTimeoutException)
		self.assertEqual(task.state, "failed")
		self.assertEqual(task.error_message, f"{self.worker.agent_name} did not finish in time")

	def test_the_first_delegation_creates_a_conversation_linked_to_parent_step_and_agent(self):
		task, _enqueue = self.queue()
		task = self.run_job(task)
		linked = frappe.db.get_value(
			"Chat Conversation",
			task.conversation,
			["parent_conversation", "step_element_id", "step_element_name"],
			as_dict=True,
		)
		self.assertEqual(
			(linked.parent_conversation, linked.step_element_id, linked.step_element_name),
			(self.parent, "Task_1", "Check visit"),
		)

	def test_a_later_request_for_the_same_step_reuses_the_conversation(self):
		first = self.run_job(self.queue()[0])
		second = self.run_job(self.queue()[0])
		self.assertEqual(first.conversation, second.conversation)

	def test_a_different_step_gets_its_own_conversation(self):
		first = self.run_job(self.queue(STEP_ONE)[0])
		second = self.run_job(self.queue(STEP_TWO)[0])
		self.assertNotEqual(first.conversation, second.conversation)

	def test_a_missing_parent_conversation_is_refused_and_nothing_is_queued(self):
		with patch("processa.a2a.step_jobs.frappe.enqueue") as enqueue:
			with self.assertRaises(frappe.ValidationError):
				step_jobs.delegate_step("no-such-chat", self.worker.name, STEP_ONE, "write it")
		enqueue.assert_not_called()
