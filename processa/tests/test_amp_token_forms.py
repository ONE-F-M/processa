# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Every AMP action form carries its own token in a hidden input (WI-005658).

Gmail's AMP form submission sends a form's fields but not the tapped submit
button's name and value. A token carried only as <button name="token"> never
reached handle_amp_action, so every Approve/Reject tap was refused with
"missing token". Each token action must now be its own small form holding
exactly one <input type="hidden" name="token"> for that action.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase
from frappe.translate import clear_cache

from processa.processa_engine.notifications.renderer import render_layout_amp
from processa.tests import test_conversation_layout as conversation
from processa.tests.test_amp_validation import ACTION_CONTENT, _validate_amp4email
from processa.tests.test_decision_card import _card_ctx
from processa.tests.test_steps_layout import STATUS_URL, _steps_ctx

ENDPOINT = "processa.api.email_actions.handle_amp_action"
LAYOUT_ON = (
	"submit:AMP.setState({ui: {err: ''}});"
	"submit-success:AMP.setState({ui: {done: true, result: event.response.message}});"
	"submit-error:AMP.setState({ui: {err: event.response.message.error || ''}})"
)


class _Forms(HTMLParser):
	"""Collect every form: its attributes, hidden token inputs, submit and plain buttons."""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.forms: list[dict] = []
		self.token_buttons: list[dict] = []
		self._form: dict | None = None
		self._button: dict | None = None

	def handle_starttag(self, tag, attrs):
		attrs = dict(attrs)
		if tag == "form":
			self._form = {"attrs": attrs, "tokens": [], "submits": [], "buttons": []}
			self.forms.append(self._form)
		elif tag == "input" and self._form is not None and attrs.get("name") == "token":
			self._form["tokens"].append(attrs)
		elif tag == "button":
			if attrs.get("name") == "token":
				self.token_buttons.append(attrs)
			self._button = {"attrs": attrs, "text": ""}

	def handle_data(self, data):
		if self._button is not None:
			self._button["text"] += data

	def handle_endtag(self, tag):
		if tag == "button" and self._button is not None:
			self._button["text"] = " ".join(self._button["text"].split())
			if self._form is not None:
				kind = "submits" if self._button["attrs"].get("type") == "submit" else "buttons"
				self._form[kind].append(self._button)
			self._button = None
		elif tag == "form":
			self._form = None


def _parse(html: str) -> _Forms:
	parser = _Forms()
	parser.feed(html)
	return parser


def _action_forms(html: str) -> list[dict]:
	"""Forms that post to handle_amp_action, reason panels excluded (they have their own fields)."""
	return [
		f
		for f in _parse(html).forms
		if ENDPOINT in (f["attrs"].get("action-xhr") or "")
		and "reason" not in (f["attrs"].get("class") or "")
	]


def _legacy_actions(confirm: bool) -> list[dict]:
	from processa.processa_engine.notifications.actions import build_email_actions

	return build_email_actions(
		"INST-TOK",
		"task-tok",
		[
			{"label": "Approve", "key": "approve", "confirm": confirm, "primary": True},
			{"label": "Reject"},
			{"label": "Return", "key": "return", "confirm": confirm},
		],
		"admin@test.com",
	)


def _legacy_html(confirm: bool, with_status: bool) -> tuple[str, list[dict]]:
	"""Render the legacy shell with an https site URL (the validator refuses http)."""
	import jinja2

	from processa.processa_engine.notifications.renderer import render_amp

	env = jinja2.Environment(
		loader=jinja2.FileSystemLoader(str(Path(__file__).resolve().parent.parent.parent)), autoescape=False
	)
	env.globals["_"] = lambda text: text
	actions = _legacy_actions(confirm)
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
		return render_amp({**ACTION_CONTENT, "actions": actions}), actions


def _labels_of(action) -> list[str]:
	"""Layouts render every action in English and Arabic; the legacy shell has one plain label."""
	label = action.get("label")
	return list(label.values()) if isinstance(label, dict) else [label]


class _TokenFormChecks:
	"""Shared checks: no token on a button, one hidden token per form, for the action on its button."""

	def assert_token_forms(self, html: str, actions: list[dict]):
		self.assertEqual(_parse(html).token_buttons, [], 'a <button> still carries name="token"')

		by_token = {a["token"]: a for a in actions if a.get("token")}
		forms = _action_forms(html)
		self.assertTrue(forms)
		seen = set()
		for form in forms:
			self.assertEqual(len(form["tokens"]), 1, form["attrs"])
			hidden = form["tokens"][0]
			self.assertEqual(hidden.get("type"), "hidden")
			action = by_token.get(hidden.get("value"))
			self.assertIsNotNone(action, "hidden token belongs to no action")
			self.assertEqual(len(form["submits"]), 1)
			submit = form["submits"][0]
			self.assertNotIn("name", submit["attrs"])
			self.assertNotIn("value", submit["attrs"])
			labels = _labels_of(action)
			if action.get("confirm"):
				# "Tap again to approve" (or its Arabic translation) names the same action
				self.assertTrue(any(label.lower() in submit["text"].lower() for label in labels), submit)
			else:
				self.assertIn(submit["text"], labels)
			seen.add(hidden["value"])
		# Every token action is reachable
		self.assertEqual(seen, set(by_token))
		return forms


class TestLegacyShellTokenForms(_TokenFormChecks, FrappeTestCase):
	def setUp(self):
		clear_cache()

	def test_every_variant_puts_the_token_in_a_hidden_input(self):
		for confirm in (False, True):
			for with_status in (False, True):
				with self.subTest(confirm=confirm, with_status=with_status):
					html, actions = _legacy_html(confirm, with_status)
					self.assertEqual("<amp-list" in html, with_status)
					forms = self.assert_token_forms(html, actions)
					self.assertEqual(len(forms), 3)
					for form in forms:
						self.assertIn("submit-success:AMP.setState({ampdone: true})", form["attrs"]["on"])
						if with_status:
							# WI-005529: inside the amp-list the server's reason is bound to amperr
							self.assertIn("submit:AMP.setState({amperr: ''})", form["attrs"]["on"])
							self.assertIn(
								"submit-error:AMP.setState({amperr: event.response.message.error || ''})",
								form["attrs"]["on"],
							)
					self.assertEqual(html.count('custom-element="amp-bind"'), 1)
					if with_status:
						self.assertEqual(html.count('[text]="amperr"'), 3)
						self.assertEqual(html.count("Could not submit. Please try in ERPNext."), 3)
					_validate_amp4email(html, f"token_forms_legacy_{int(confirm)}_{int(with_status)}")

	def test_a_confirm_action_arms_first_and_submits_its_own_token(self):
		html, actions = _legacy_html(confirm=True, with_status=True)
		approve = next(a for a in actions if a["key"] == "approve")
		form = next(f for f in _action_forms(html) if f["tokens"][0]["value"] == approve["token"])
		self.assertEqual(form["buttons"][0]["attrs"]["on"], "tap:AMP.setState({armed: 'approve'})")
		self.assertEqual(form["buttons"][0]["text"], "Approve")
		self.assertEqual(form["submits"][0]["text"], "Tap again to approve")
		self.assertEqual(form["buttons"][1]["text"], "Cancel")
		self.assertIn("[hidden]=\"ampdone || armed != 'approve'\"", html)
		self.assertEqual(html.count('[hidden]="!!armed || ampdone"'), 3)

	def test_link_actions_stay_links_without_a_form(self):
		from processa.processa_engine.notifications.renderer import render_amp

		with patch("processa.processa_engine.notifications.renderer.frappe") as mock_frappe:
			mock_frappe.utils.get_url.return_value = "https://erp.one-fm.com"
			html = render_amp(ACTION_CONTENT)
		self.assertEqual(_action_forms(html), [])
		self.assertIn('href="https://erp.one-fm.com/api/approve"', html)
		self.assertNotIn('custom-element="amp-form"', html)
		self.assertNotIn('custom-element="amp-bind"', html)
		_validate_amp4email(html, "token_forms_links_only")


class TestLayoutTokenForms(_TokenFormChecks, FrappeTestCase):
	def setUp(self):
		clear_cache()

	def _check_layout(self, html: str, actions: list[dict], label: str):
		forms = self.assert_token_forms(html, actions)
		for form in forms:
			self.assertEqual(form["attrs"]["on"], LAYOUT_ON)
		self.assertIn("<div submit-error>", html)
		self.assertIn("Nothing changed in ERPNext. Try again.", html)
		_validate_amp4email(html, label)
		return forms

	def test_decision_card_and_steps(self):
		for name, build in (("card", _card_ctx), ("steps", _steps_ctx)):
			for status in ("", STATUS_URL):
				with self.subTest(layout=name, status=bool(status)):
					ctx = build(status_url=status)
					html = render_layout_amp(ctx)
					forms = self._check_layout(html, ctx["actions"], f"token_forms_{name}_{bool(status)}")
					# Approve (simple) and the Reject "Tap again" form, in each language copy; Sign Off stays a link
					self.assertEqual({f["tokens"][0]["value"] for f in forms}, {"tok-a", "tok-r"})
					self.assertEqual(len(forms) % 2, 0)
					self.assertIn('href="https://erp.example.com/app/leave-application/LA-1"', html)

	def test_the_confirm_first_tap_only_arms(self):
		html = render_layout_amp(_card_ctx())
		self.assertIn(
			'<button type="button" class="btn outline" on="tap:AMP.setState({ui: {armed: \'reject\'}})">Reject</button>',
			html,
		)
		reject = next(f for f in _action_forms(html) if f["tokens"][0]["value"] == "tok-r")
		self.assertEqual(reject["attrs"].get("class"), "confirm")
		self.assertEqual(reject["attrs"].get("[hidden]"), "ui.armed != 'reject'")


class TestConversationTokenForms(_TokenFormChecks, FrappeTestCase):
	"""The conversation layout's task action uses the same partial; the reply and note forms are unchanged."""

	setUp = conversation.TestConversationLayout.setUp
	_ctx = conversation.TestConversationLayout._ctx

	def test_conversation_task_action_is_its_own_form(self):
		ctx = self._ctx({"notifyLayout": "chat", "notifyConversation": json.dumps(conversation.CONV)})
		html = render_layout_amp({**ctx, "status_url": ""})
		forms = self.assert_token_forms(html, ctx["actions"])
		# One form per language copy, each holding only the Resolve token
		self.assertEqual({f["tokens"][0]["value"] for f in forms}, {"tok-resolve"})
		self.assertEqual(forms[0]["attrs"]["on"], LAYOUT_ON)
