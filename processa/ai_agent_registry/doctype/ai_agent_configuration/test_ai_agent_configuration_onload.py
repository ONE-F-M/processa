# Copyright (c) 2026, Kartik Sharma and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase


class TestAIAgentConfigurationOnload(FrappeTestCase):
	def test_draft_agent_shows_not_enabled_notice(self):
		doc = frappe.get_doc({"doctype": "AI Agent Configuration", "lifecycle_status": "Draft"})
		with patch("frappe.msgprint") as msgprint:
			doc.onload()
		msgprint.assert_called_once_with("Draft: this agent has not been enabled.", indicator="orange")

	def test_live_agent_shows_no_notice(self):
		doc = frappe.get_doc({"doctype": "AI Agent Configuration", "lifecycle_status": "Live"})
		with patch("frappe.msgprint") as msgprint:
			doc.onload()
		msgprint.assert_not_called()
