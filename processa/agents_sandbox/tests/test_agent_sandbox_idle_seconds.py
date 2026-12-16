# Copyright (c) 2026, one-fm and contributors
"""A session is idle only when none of its commands is still running: a spec run with video outlasts the idle limit."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from processa.agents_sandbox.sandbox import reaper


def idle_for(*, running=False, finished=None, created=None, registered=None):
	"""_idle_seconds for a session whose commands are as described. finished and created are datetimes or None."""
	def get_value(doctype, filters, field, order_by=None):
		return finished if field == "done_at" else created

	session = SimpleNamespace(name="s1", registered_at=registered, started_at=registered)
	with patch.object(reaper, "frappe") as frappe_mock, patch.object(reaper, "now_datetime", datetime.now):
		frame = frappe_mock.db
		frame.exists.return_value = running
		frame.get_value.side_effect = get_value
		return reaper._idle_seconds(session)


def ago(seconds):
	return datetime.now() - timedelta(seconds=seconds)


class TestIdleSeconds(unittest.TestCase):
	def test_a_command_still_running_means_the_session_is_not_idle(self):
		self.assertEqual(idle_for(running=True, created=ago(1200)), 0)

	def test_the_time_counts_from_the_last_command_to_finish_not_to_start(self):
		self.assertLess(idle_for(finished=ago(30), created=ago(1500)), 60)

	def test_with_no_finished_command_the_time_counts_from_the_last_one_created(self):
		self.assertGreater(idle_for(created=ago(900)), 800)

	def test_with_no_command_at_all_the_time_counts_from_registration(self):
		self.assertGreater(idle_for(registered=ago(700)), 600)

	def test_the_query_for_a_running_command_asks_for_pending_and_delivered(self):
		session = SimpleNamespace(name="s1", registered_at=ago(5), started_at=ago(5))
		with patch.object(reaper, "frappe") as frappe_mock, patch.object(reaper, "now_datetime", datetime.now):
			db = frappe_mock.db
			db.exists.return_value = False
			db.get_value.return_value = None
			reaper._idle_seconds(session)
		filters = frappe_mock.db.exists.call_args.args[1]
		self.assertEqual(filters["state"], ["in", ["pending", "delivered"]])
