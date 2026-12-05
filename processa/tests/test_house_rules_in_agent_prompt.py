# Copyright (c) 2026, one-fm and contributors
"""An agent with Include House Rules gets the ai-instructions rule files in full in its system prompt."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import (
	HOUSE_RULES_CACHE_KEY,
	HOUSE_RULES_FILES,
	get_agent_config,
)
from processa.ai_agent_registry.provisioning.context_assembler import (
	HOUSE_RULES_HEADER,
	build_static_context_from_config,
)

AGENT_ID = "test_house_rules_agent"
READ_FILE = "processa.agents_sandbox.customization.github_sync.read_file"


def fake_rule_file(*, token, repo, path, ref):
	return f"Rule text from {path}"


class TestHouseRulesInAgentPrompt(FrappeTestCase):
	def setUp(self):
		engine_trigger = patch("processa.processa_engine.triggers.on_doc_event")
		engine_trigger.start()
		self.addCleanup(engine_trigger.stop)
		token = patch("frappe.model.document.Document.get_password", return_value="test-token")
		token.start()
		self.addCleanup(token.stop)
		frappe.cache.delete_value(HOUSE_RULES_CACHE_KEY)
		self.addCleanup(frappe.cache.delete_value, HOUSE_RULES_CACHE_KEY)
		frappe.delete_doc("AI Agent Configuration", "House Rules Test Agent", force=True, ignore_missing=True)
		self.config = frappe.get_doc(
			{
				"doctype": "AI Agent Configuration",
				"agent_name": "House Rules Test Agent",
				"agent_id": AGENT_ID,
				"agent_framework": "LangGraph",
				"enabled": 1,
				"system_prompt": "You write code.",
				"include_house_rules": 1,
			}
		).insert()

	def test_flag_on_puts_every_rule_file_in_the_prompt(self):
		with patch(READ_FILE, side_effect=fake_rule_file):
			config = get_agent_config(AGENT_ID)
		prompt = build_static_context_from_config(config)
		self.assertIn(HOUSE_RULES_HEADER, prompt)
		self.assertIn("open_pull_request", prompt)
		for name in HOUSE_RULES_FILES:
			self.assertIn(f"Rule text from one-fm-standards/rules/{name}", prompt)
		self.assertLess(prompt.index("You write code."), prompt.index(HOUSE_RULES_HEADER))

	def test_flag_off_leaves_the_prompt_unchanged(self):
		self.config.db_set("include_house_rules", 0)
		frappe.clear_document_cache("AI Agent Configuration", self.config.name)
		with patch(READ_FILE, side_effect=fake_rule_file) as read_file:
			config = get_agent_config(AGENT_ID)
		self.assertEqual(config["house_rules"], "")
		self.assertNotIn(HOUSE_RULES_HEADER, build_static_context_from_config(config))
		read_file.assert_not_called()

	def test_rules_are_cached_and_a_repo_change_shows_after_expiry(self):
		with patch(READ_FILE, side_effect=fake_rule_file) as read_file:
			get_agent_config(AGENT_ID)
			get_agent_config(AGENT_ID)
		self.assertEqual(read_file.call_count, len(HOUSE_RULES_FILES))

		frappe.cache.delete_value(HOUSE_RULES_CACHE_KEY)
		with patch(READ_FILE, return_value="Changed rule text"):
			config = get_agent_config(AGENT_ID)
		self.assertIn("Changed rule text", config["house_rules"])

	def test_missing_rule_file_raises(self):
		with patch(READ_FILE, return_value=None):
			self.assertRaises(frappe.ValidationError, get_agent_config, AGENT_ID)

	def test_missing_github_token_raises(self):
		with patch("frappe.model.document.Document.get_password", return_value=None):
			self.assertRaises(frappe.ValidationError, get_agent_config, AGENT_ID)
