# Copyright (c) 2026, one-fm and contributors
"""The AI Agent Configuration form script shows an intro banner while the agent is a Draft."""

from __future__ import annotations

import os

import frappe
from frappe.tests.utils import FrappeTestCase

BANNER = 'frm.set_intro(__("Draft: this agent has not been enabled."), "yellow");'


def _form_script() -> str:
	path = os.path.join(
		frappe.get_app_path("processa"),
		"ai_agent_registry",
		"doctype",
		"ai_agent_configuration",
		"ai_agent_configuration.js",
	)
	with open(path, encoding="utf-8") as handle:
		return handle.read()


class TestDraftBanner(FrappeTestCase):
	def test_the_banner_text_is_set_for_a_draft_agent(self):
		script = _form_script()
		self.assertIn(BANNER, script)
		self.assertIn('frm.doc.lifecycle_status !== "Draft"', script)

	def test_the_banner_is_wired_into_refresh(self):
		self.assertIn("frm.events.show_draft_notice(frm);", _form_script())
