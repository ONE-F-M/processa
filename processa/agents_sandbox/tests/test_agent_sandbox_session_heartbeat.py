# Copyright (c) 2026, one-fm and contributors
"""A container busy with a long command shows it is alive without being handed a command."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.agents_sandbox.sandbox import session as sessions
from processa.api import sandbox_session as api


class TestSessionHeartbeat(unittest.TestCase):
	def test_it_stamps_the_session_and_nothing_else(self):
		session = MagicMock()
		with (
			patch.object(sessions, "now_datetime", return_value="NOW"),
			patch.object(sessions, "frappe") as frappe,
		):
			self.assertIsNone(sessions.heartbeat(session))
		session.db_set.assert_called_once_with("last_heartbeat", "NOW", update_modified=False)
		# it never reaches the command queue or the database itself, so it can never mark a command delivered
		self.assertEqual(frappe.mock_calls, [])

	def test_it_leaves_the_state_alone_so_a_closing_session_stays_closing(self):
		session = MagicMock()
		with patch.object(sessions, "now_datetime", return_value="NOW"):
			sessions.heartbeat(session)
		self.assertEqual([call.args[0] for call in session.db_set.call_args_list], ["last_heartbeat"])


# Frappe wraps a whitelisted function in a type check that needs a running site; the function itself is what is tried here.
heartbeat_endpoint = getattr(api.heartbeat, "__wrapped__", api.heartbeat)


class TestHeartbeatEndpoint(unittest.TestCase):
	def test_a_signed_session_is_marked_alive_and_gets_no_command(self):
		session = SimpleNamespace(name="S-1")
		with (
			patch.object(api, "_signed_session", return_value=session),
			patch.object(api.sessions, "heartbeat") as beat,
			patch.object(api.sessions, "next_command") as next_command,
		):
			self.assertEqual(heartbeat_endpoint(), {"accepted": True})
		beat.assert_called_once_with(session)
		next_command.assert_not_called()

	def test_a_request_not_signed_by_a_live_session_is_refused_and_changes_nothing(self):
		with (
			patch.object(api, "_signed_session", return_value=None),
			patch.object(api.sessions, "heartbeat") as beat,
		):
			self.assertEqual(heartbeat_endpoint(), {"accepted": False})
		beat.assert_not_called()
