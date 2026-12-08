# Copyright (c) 2026, one-fm and contributors
"""Orchestrator run progress: the agent, A2A state, last sandbox call and branch of a run."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from processa.a2a.tests.test_agent_delegation import _task
from processa.api import instances as instances_api
from processa.processa_engine.instances import listing
from processa.tests.test_adhoc_activity_log import _instance

test_ignore = ["BPMN Process Instance", "BPMN Process Model"]


def _call(worker: str, minutes_ago: int, commit_sha: str | None = None, work_item: str | None = None):
	"""An Agent Sandbox Run of the worker instance, started minutes_ago minutes ago."""
	doc = frappe.get_doc(
		{
			"doctype": "Agent Sandbox Run",
			"state": "completed",
			"caller_instance": worker,
			"started_at": add_to_date(now_datetime(), minutes=-minutes_ago),
			"commit_sha": commit_sha,
			"work_item": work_item,
		}
	)
	doc.flags.ignore_mandatory = True
	doc.flags.ignore_links = True
	doc.insert(ignore_permissions=True, ignore_mandatory=True)  # test fixture row
	return doc


class TestOrchestratorProgress(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()

	def _run(self, state="working"):
		"""An Orchestrator instance that delegated to a worker instance; returns both and the task."""
		orchestrator = _instance()
		worker = _instance()
		task = _task(caller_instance=orchestrator.name, state=state)
		task.db_set("instance", worker.name)
		return orchestrator.name, worker.name, task

	def test_agent_state_and_last_call_are_returned(self):
		orchestrator, worker, task = self._run()
		call = _call(worker, 5)
		progress = listing.orchestrator_progress(orchestrator)
		self.assertEqual(
			set(progress),
			{"instance_status", "agent", "state", "last_call", "seconds_since_last_call", "branch", "possibly_stuck"},
		)
		self.assertEqual(progress["agent"], task.agent_configuration)
		self.assertEqual(progress["state"], "working")
		self.assertEqual(progress["last_call"], str(call.started_at))
		self.assertGreaterEqual(progress["seconds_since_last_call"], 290)
		self.assertLessEqual(progress["seconds_since_last_call"], 310)

	def test_last_call_is_the_newest_started_at(self):
		orchestrator, worker, _task_doc = self._run()
		_call(worker, 20)
		newest = _call(worker, 2)
		_call(worker, 12)
		self.assertEqual(listing.orchestrator_progress(orchestrator)["last_call"], str(newest.started_at))

	def test_no_task_returns_empty(self):
		self.assertEqual(listing.orchestrator_progress(_instance().name), {})

	def test_no_branch_until_a_commit_sha_exists(self):
		orchestrator, worker, _task_doc = self._run()
		_call(worker, 5, work_item="branch-a")
		self.assertIsNone(listing.orchestrator_progress(orchestrator)["branch"])

		_call(worker, 3, commit_sha="abc1234", work_item="branch-b")
		_call(worker, 1, work_item="branch-c")
		self.assertEqual(listing.orchestrator_progress(orchestrator)["branch"], "branch-b")

	def test_31_minutes_working_is_stuck(self):
		orchestrator, worker, _task_doc = self._run("working")
		_call(worker, 31)
		self.assertTrue(listing.orchestrator_progress(orchestrator)["possibly_stuck"])

	def test_10_minutes_working_is_not_stuck(self):
		orchestrator, worker, _task_doc = self._run("working")
		_call(worker, 10)
		self.assertFalse(listing.orchestrator_progress(orchestrator)["possibly_stuck"])

	def test_completed_is_not_stuck(self):
		orchestrator, worker, _task_doc = self._run("completed")
		_call(worker, 120)
		self.assertFalse(listing.orchestrator_progress(orchestrator)["possibly_stuck"])

	def test_no_call_falls_back_to_task_creation(self):
		orchestrator, _worker, task = self._run("submitted")
		self.assertFalse(listing.orchestrator_progress(orchestrator)["possibly_stuck"])
		task.db_set("creation", add_to_date(now_datetime(), minutes=-45))
		progress = listing.orchestrator_progress(orchestrator)
		self.assertTrue(progress["possibly_stuck"])
		self.assertIsNone(progress["last_call"])

	def test_the_instance_status_is_returned(self):
		orchestrator, worker, _task_doc = self._run()
		_call(worker, 5)
		self.assertEqual(listing.orchestrator_progress(orchestrator)["instance_status"], "Active")

	def test_a_run_that_ended_is_never_stuck(self):
		orchestrator, worker, _task_doc = self._run("working")
		_call(worker, 120)
		frappe.db.set_value("BPMN Process Instance", orchestrator, "status", "Completed")
		progress = listing.orchestrator_progress(orchestrator)
		self.assertEqual(progress["instance_status"], "Completed")
		self.assertFalse(progress["possibly_stuck"])

	def test_endpoint_returns_the_progress(self):
		orchestrator, _worker, task = self._run()
		self.assertEqual(instances_api.get_orchestrator_progress(orchestrator)["agent"], task.agent_configuration)

	def test_no_instance_read_raises_permission_error(self):
		orchestrator, worker, _task_doc = self._run()
		_call(worker, 5)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			listing.orchestrator_progress(orchestrator)
