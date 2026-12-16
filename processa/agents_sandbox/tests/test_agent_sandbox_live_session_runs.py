# Copyright (c) 2026, one-fm and contributors
"""A run still going in a live sandbox session is not settled as stale: the sandbox service never knows session runs."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from processa.agents_sandbox.sandbox import reaper


def ago(seconds):
	return datetime.now() - timedelta(seconds=seconds)


def since(moment):
	return (datetime.now() - moment).total_seconds()


def live(*, command_session="s1", session_state="active", beat=None):
	"""_runs_in_a_live_session for a run whose waiting command and session are as described."""
	def get_value(doctype, filters, fields=None, **kwargs):
		if fields == "session":
			return command_session
		return (session_state, beat)

	run = SimpleNamespace(name="r1")
	with patch.object(reaper, "frappe") as frappe_mock, patch.object(reaper, "_seconds_since", since):
		frappe_mock.db.get_value.side_effect = get_value
		return reaper._runs_in_a_live_session(run), frappe_mock.db.get_value


class TestRunsInALiveSession(unittest.TestCase):
	def test_a_waiting_command_in_a_session_that_still_answers_is_live(self):
		self.assertTrue(live(beat=ago(20))[0])

	def test_a_run_with_no_waiting_command_is_not_live(self):
		self.assertFalse(live(command_session=None)[0])

	def test_a_session_silent_for_over_five_minutes_is_not_live(self):
		self.assertFalse(live(beat=ago(6 * 60))[0])

	def test_a_session_that_never_beat_is_not_live(self):
		self.assertFalse(live(beat=None)[0])

	def test_a_lost_or_closed_session_is_not_live(self):
		for state in ("lost", "closed"):
			self.assertFalse(live(session_state=state, beat=ago(5))[0], state)

	def test_the_query_asks_for_the_runs_pending_and_delivered_commands(self):
		_, get_value = live(beat=ago(5))
		filters = get_value.call_args_list[0].args[1]
		self.assertEqual(filters, {"run": "r1", "state": ["in", ["pending", "delivered"]]})


class TestSettleIfDeadKeepsLiveSessionRuns(unittest.TestCase):
	def setUp(self):
		patcher = patch.object(reaper, "_seconds_since", since)
		patcher.start()
		self.addCleanup(patcher.stop)

	def run_obj(self, action="run_specs", started=None, beat=None):
		started = started or ago(12 * 60)
		return SimpleNamespace(name="r1", action=action, started_at=started, last_heartbeat=beat, creation=started)

	def test_a_silent_spec_run_in_a_live_session_is_left_alone_without_asking_the_sandbox(self):
		with patch.object(reaper, "_runs_in_a_live_session", return_value=True), \
			patch.object(reaper, "_sandbox_status") as status, patch.object(reaper, "_settle") as settle:
			self.assertFalse(reaper.settle_if_dead(self.run_obj()))
		status.assert_not_called()
		settle.assert_not_called()

	def test_a_silent_run_outside_a_live_session_still_goes_to_the_sandbox_check(self):
		with patch.object(reaper, "_runs_in_a_live_session", return_value=False), \
			patch.object(reaper, "_sandbox_status", return_value=None), patch.object(reaper, "_settle") as settle:
			self.assertTrue(reaper.settle_if_dead(self.run_obj()))
		self.assertIn("restarted", settle.call_args.args[2])

	def test_the_deadline_still_ends_a_run_in_a_live_session(self):
		old = self.run_obj(started=ago(46 * 60))
		with patch.object(reaper, "_runs_in_a_live_session", return_value=True), patch.object(reaper, "_settle") as settle:
			self.assertTrue(reaper.settle_if_dead(old))
		self.assertEqual(settle.call_args.args[1], "timed_out")


if __name__ == "__main__":
	unittest.main()
