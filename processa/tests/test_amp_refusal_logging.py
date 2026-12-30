# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""A refused email tap is logged with its reason, and the email shows that reason instead of fixed text."""

from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.translate import clear_cache

from processa.api import email_actions
from processa.processa_engine.notifications.renderer import render_layout_amp
from processa.tests.test_amp_validation import ACTION_CONTENT, _validate_amp4email
from processa.tests.test_decision_card import _card_ctx
from processa.tests.test_reason_actions import _reason_card
from processa.tests.test_steps_layout import STATUS_URL, _steps_ctx
from processa.tests.test_todo_actions import _make_expired_token, _make_token, _mock_secret, _setup_request


class TestRefusedTapIsLogged(FrappeTestCase):
	def setUp(self):
		# An in-memory cache, so the throttle is tested without depending on a running Redis
		store = {}
		for name, fake in (
			("get_value", lambda key, **kwargs: store.get(key)),
			("set_value", lambda key, val, **kwargs: store.__setitem__(key, val)),
		):
			cache_patch = patch.object(frappe.cache, name, side_effect=fake)
			cache_patch.start()
			self.addCleanup(cache_patch.stop)

	def tearDown(self):
		frappe.set_user("Administrator")

	def _tap(self, token=None, complete_side_effect=None):
		"""Post a tap; returns the response, the status code and the log_error mock."""
		_setup_request(source_origin="user@test.com")
		frappe.local.response.http_status_code = None
		with (
			_mock_secret(),
			patch("processa.api.instances.complete_task") as complete,
			patch.object(frappe, "set_user"),
			patch.object(email_actions.frappe, "log_error") as log_error,
		):
			complete.side_effect = complete_side_effect
			result = email_actions.handle_amp_action(token=token)
		return result, frappe.local.response.http_status_code, log_error

	def _only_log(self, log_error):
		log_error.assert_called_once()
		return log_error.call_args.kwargs

	def test_a_missing_token_is_a_logged_403(self):
		result, status, log_error = self._tap()

		self.assertEqual(status, 403)
		self.assertEqual(
			result["error"], "This action link is incomplete. Please open the document in ERPNext."
		)
		self.assertEqual(self._only_log(log_error)["title"], "AMP action refused: missing token")

	def test_unsigned_junk_is_logged_once_a_minute(self):
		for token in (None, "tampered.XXXX"):
			first, _status, first_log = self._tap(token)
			second, status, second_log = self._tap(token)

			self.assertEqual(first, second)
			self.assertEqual(status, 403)
			first_log.assert_called_once()
			second_log.assert_not_called()

	def test_a_tampered_token_is_a_logged_403(self):
		result, status, log_error = self._tap("tampered.XXXX")

		self.assertEqual(status, 403)
		self.assertEqual(
			result["error"], "This action link is not valid. Please open the document in ERPNext."
		)
		log = self._only_log(log_error)
		self.assertEqual(log["title"], "AMP action refused: invalid token")
		self.assertIsNone(log["reference_name"])

	def test_an_expired_token_logs_who_and_which_task(self):
		token = _make_expired_token()
		result, status, log_error = self._tap(token)

		self.assertEqual(status, 403)
		self.assertEqual(
			result["error"], "This action link has expired. Please open the document in ERPNext."
		)
		log = self._only_log(log_error)
		self.assertEqual(log["title"], "AMP action refused: expired token")
		self.assertEqual(log["reference_doctype"], "BPMN Process Instance")
		self.assertEqual(log["reference_name"], "INST-001")
		for text in ("User: user@test.com", "Instance: INST-001", "Task: task-uuid", "Action: Approve"):
			self.assertIn(text, log["message"])
		self.assertNotIn(token, log["message"])

	def test_a_conversation_token_is_a_logged_403(self):
		from processa.processa_engine.notifications.token import generate_conversation_token

		with _mock_secret():
			token = generate_conversation_token("INST-001", "task-uuid", "user@test.com", "reply")
		result, status, log_error = self._tap(token)

		self.assertEqual(status, 403)
		self.assertIn("cannot be used to action a task", result["error"])
		self.assertEqual(self._only_log(log_error)["title"], "AMP action refused: wrong token type")

	def test_a_validation_error_is_a_logged_400_with_the_real_reason(self):
		token = _make_token()
		result, status, log_error = self._tap(token, frappe.ValidationError("Leave balance is not enough"))

		self.assertEqual(status, 400)
		self.assertEqual(result["error"], "Leave balance is not enough")
		log = self._only_log(log_error)
		self.assertEqual(log["title"], "AMP action refused: validation error")
		self.assertIn("Leave balance is not enough", log["message"])
		self.assertEqual(log["reference_name"], "INST-001")
		self.assertNotIn(token, log["message"])

	def test_a_permission_error_is_a_logged_403(self):
		result, status, log_error = self._tap(_make_token(), frappe.PermissionError("no write on ToDo"))

		self.assertEqual(status, 403)
		self.assertEqual(
			result["error"],
			"You do not have permission to take this action. Please open the document in ERPNext.",
		)
		log = self._only_log(log_error)
		self.assertEqual(log["title"], "AMP action refused: permission denied")
		self.assertIn("no write on ToDo", log["message"])

	def test_an_already_actioned_task_is_not_logged(self):
		result, status, log_error = self._tap(
			_make_token(),
			frappe.ValidationError("Task 'task-uuid' not found in the active tasks of this instance."),
		)

		self.assertIsNone(status)
		self.assertEqual(result["message"], "Someone has already acted on this task.")
		log_error.assert_not_called()

	def test_a_crash_keeps_its_single_existing_log(self):
		result, status, log_error = self._tap(_make_token(), RuntimeError("boom"))

		self.assertEqual(status, 500)
		self.assertEqual(result["error"], "An error occurred. Please try in ERPNext.")
		self.assertEqual(self._only_log(log_error)["title"], "AMP action callback failed")

	def test_a_failing_log_does_not_change_the_answer(self):
		_setup_request()
		frappe.local.response.http_status_code = None
		with patch.object(email_actions.frappe, "log_error", side_effect=Exception("log down")):
			result = email_actions.handle_amp_action(token=None)

		self.assertEqual(frappe.local.response.http_status_code, 403)
		self.assertIn("incomplete", result["error"])


class TestEmailShowsTheReason(FrappeTestCase):
	"""The submit-error block shows the server's message.error, and keeps the fixed text when there is none."""

	def setUp(self):
		clear_cache()

	def _amp_shell(self, with_status: bool) -> str:
		import jinja2

		from processa.processa_engine.notifications.actions import build_email_actions
		from processa.processa_engine.notifications.renderer import render_amp

		env = jinja2.Environment(
			loader=jinja2.FileSystemLoader(str(Path(__file__).resolve().parent.parent.parent)),
			autoescape=False,
		)
		actions = build_email_actions(
			"INST-1", "task-1", [{"label": "Approve", "primary": True}], "admin@test.com"
		)
		with (
			patch("processa.processa_engine.notifications.renderer.frappe") as mock_frappe,
			patch(
				"processa.processa_engine.notifications.renderer._get_template",
				side_effect=lambda p: env.get_template(p),
			),
			patch(
				"processa.processa_engine.notifications.token.generate_status_token",
				side_effect=None if with_status else Exception("no status"),
				return_value="status-token",
			),
		):
			mock_frappe.utils.get_url.return_value = "https://erp.one-fm.com"
			return render_amp({**ACTION_CONTENT, "actions": actions})

	def test_the_live_status_form_binds_the_server_reason(self):
		html = self._amp_shell(with_status=True)

		self.assertIn("<amp-list", html)
		self.assertIn(
			"on=\"submit:AMP.setState({amperr: ''});"
			"submit-error:AMP.setState({amperr: event.response.message.error || ''});"
			"submit-success:AMP.setState({ampdone: true})\"",
			html,
		)
		self.assertIn(
			'<p class="submit-error" [hidden]="!!amperr">Could not submit. Please try in ERPNext.</p>', html
		)
		self.assertIn('<p class="submit-error" hidden [hidden]="!amperr" [text]="amperr"></p>', html)
		_validate_amp4email(html, "refusal_shell_status")

	def test_the_form_without_live_status_is_unchanged(self):
		html = self._amp_shell(with_status=False)

		self.assertNotIn("<amp-list", html)
		self.assertNotIn("amperr", html)
		self.assertIn('<p class="submit-error">{{ message.error }}</p>', html)
		_validate_amp4email(html, "refusal_shell_plain")

	def test_the_card_steps_and_reason_forms_bind_the_server_reason(self):
		for name, ctx in (
			("card", _card_ctx),
			("steps", _steps_ctx),
			("reason", _reason_card),
		):
			for status in (STATUS_URL, ""):
				html = render_layout_amp(ctx(status_url=status))
				self.assertIn("<div submit-error>", html, name)
				self.assertIn("submit:AMP.setState({ui: {err: ''}})", html, name)
				self.assertIn(
					"submit-success:AMP.setState({ui: {done: true, result: event.response.message}})",
					html,
					name,
				)
				self.assertIn(
					"submit-error:AMP.setState({ui: {err: event.response.message.error || ''}})", html, name
				)
				self.assertIn(
					'<span [hidden]="!!ui.err">Nothing changed in ERPNext. Try again.</span>'
					'<span hidden [hidden]="!ui.err" [text]="ui.err"></span>',
					html,
					name,
				)
				_validate_amp4email(html, f"refusal_{name}_{'status' if status else 'plain'}")
