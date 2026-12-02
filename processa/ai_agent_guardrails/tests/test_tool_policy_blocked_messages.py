# Copyright (c) 2026, one-fm and contributors
"""A blocked tool names itself and its rule, and text-argument tools are not blocked by a label."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_guardrails import tool_policy as tp

PROTECTED = "ZZ Protected Alpha"
RULE = {
	"name": "Deny changes to executable code",
	"action": tp.DENY,
	"category": "",
	"doctypes": {PROTECTED.lower()},
	"tools": set(),
	"limits": [],
	"message": "test rule fired.",
	"exempt_agents": set(),
	"respect_user_permissions": False,
}


class TestBlockedMessage(FrappeTestCase):
	def test_it_names_the_tool_the_rule_and_what_to_do_instead(self):
		decision = tp.PolicyDecision(
			outcome=tp.DENY, reason="that is not allowed.", rule=RULE["name"], tool="update_script"
		)
		text = decision.as_tool_result()

		self.assertIn("'update_script'", text)
		self.assertIn(f"'{RULE['name']}'", text)
		self.assertIn("what they can do instead", text)

	def test_a_guarded_call_carries_the_tool_name_into_the_message(self):
		decision = tp.PolicyDecision(outcome=tp.DENY, reason="no.", rule="R")
		with patch.object(tp, "evaluate", return_value=decision), patch.object(tp, "_record_violation"):
			with self.assertRaises(tp.PolicyViolation) as caught:
				tp.guard(lambda **kw: "ran", "scan_codebase_for_process")()

		self.assertIn("'scan_codebase_for_process'", str(caught.exception))


class TestTextArgumentTools(FrappeTestCase):
	def _evaluate(self, tool: str, arguments: dict):
		with patch.object(tp, "load_rules", return_value=[RULE]):
			return tp.evaluate(tool, arguments, agent_config="Some Agent")

	def test_a_process_label_equal_to_a_protected_doctype_does_not_block_the_scan(self):
		self.assertTrue(self._evaluate("scan_codebase_for_process", {"process_elements": [PROTECTED]}).allowed)

	def test_a_search_term_equal_to_a_protected_doctype_does_not_block_the_process_search(self):
		self.assertTrue(self._evaluate("search_processes_on_production", {"query": PROTECTED}).allowed)

	def test_the_same_value_still_blocks_a_tool_that_acts_on_records(self):
		self.assertFalse(self._evaluate("update_record", {"doctype": PROTECTED}).allowed)
