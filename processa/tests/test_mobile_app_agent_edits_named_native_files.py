# Copyright (c) 2026, one-fm and contributors
"""The Mobile App Agent may change android/ and ios/ files a work order names, and its base_branch is staging."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import mobile_app_agent_edits_named_native_files as p
from processa.patches.v1_0.seed_mobile_app_agent_config import _SYSTEM_PROMPT

TEST_AGENT = "Native Files Test Agent"


class TestMobileAppAgentEditsNamedNativeFiles(FrappeTestCase):
	def setUp(self):
		engine_trigger = patch("processa.processa_engine.triggers.on_doc_event")
		engine_trigger.start()
		self.addCleanup(engine_trigger.stop)
		agent = patch.object(p, "AGENT", TEST_AGENT)
		agent.start()
		self.addCleanup(agent.stop)
		frappe.delete_doc("AI Agent Configuration", TEST_AGENT, force=True, ignore_missing=True)
		self.config = frappe.get_doc(
			{
				"doctype": "AI Agent Configuration",
				"agent_name": TEST_AGENT,
				"agent_id": "native_files_test_agent",
				"agent_framework": "LangGraph",
				"enabled": 1,
				"system_prompt": _SYSTEM_PROMPT,
				"constants": [
					{
						"constant_name": "repo",
						"constant_value": "ONE-F-M/mobile_app_ionic",
						"constant_type": "String",
					},
					{
						"constant_name": "base_branch",
						"constant_value": "version-15",
						"constant_type": "String",
					},
				],
			}
		).insert()

	def stored(self):
		prompt = frappe.db.get_value("AI Agent Configuration", TEST_AGENT, "system_prompt")
		base_branch = frappe.db.get_value(
			"AI Agent Constant", {"parent": TEST_AGENT, "constant_name": "base_branch"}, "constant_value"
		)
		return prompt, base_branch

	def test_seeded_prompt_allows_named_native_files_and_base_branch_is_staging(self):
		p.execute()
		prompt, base_branch = self.stored()
		self.assertNotIn(p.OLD_LINE, prompt)
		self.assertIn("android/ or ios/ only when the work order names", prompt)
		self.assertIn("Never touch .github/.", prompt)
		self.assertEqual(prompt, _SYSTEM_PROMPT.replace(p.OLD_LINE, p.NEW_LINE))
		self.assertEqual(base_branch, "staging")

	def test_running_twice_changes_nothing_more(self):
		p.execute()
		first = self.stored()
		p.execute()
		self.assertEqual(self.stored(), first)

	def test_hand_edited_prompt_and_base_branch_are_left_alone(self):
		edited = _SYSTEM_PROMPT.replace(p.OLD_LINE, "- Never touch android/ or ios/ on this site.")
		frappe.db.set_value("AI Agent Configuration", TEST_AGENT, "system_prompt", edited)
		frappe.db.set_value(
			"AI Agent Constant",
			{"parent": TEST_AGENT, "constant_name": "base_branch"},
			"constant_value",
			"release",
		)
		p.execute()
		self.assertEqual(self.stored(), (edited, "release"))
