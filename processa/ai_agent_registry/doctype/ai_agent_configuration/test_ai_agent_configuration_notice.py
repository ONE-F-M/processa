# Copyright (c) 2026, Kartik Sharma and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

DRAFT_NOTICE = "Draft: this agent has not been enabled."


def _onload_messages(lifecycle_status):
	"""Run onload on an unsaved agent and return the messages it queued."""
	frappe.local.message_log = []
	doc = frappe.get_doc(
		{
			"doctype": "AI Agent Configuration",
			"agent_name": "_Test Notice Agent",
			"agent_id": "_test_notice_agent",
			"agent_framework": "LangGraph",
			"lifecycle_status": lifecycle_status,
		}
	)
	doc.onload()
	return list(frappe.local.message_log)


class TestAIAgentConfigurationNotice(FrappeTestCase):
	"""Draft agents show a notice on the form; Live agents show none."""

	def tearDown(self):
		"""Clear the queued messages so they do not leak into other tests."""
		frappe.local.message_log = []

	def test_draft_agent_gets_orange_notice(self):
		"""A Draft agent queues the not-enabled notice with orange indicator."""
		messages = _onload_messages("Draft")

		self.assertEqual(len(messages), 1)
		self.assertEqual(messages[0]["message"], DRAFT_NOTICE)
		self.assertEqual(messages[0]["indicator"], "orange")

	def test_live_agent_gets_no_notice(self):
		"""A Live agent queues no message on load."""
		self.assertEqual(_onload_messages("Live"), [])
