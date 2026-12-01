# Copyright (c) 2026, one-fm and contributors
"""Logix's clarify prompt carries the known facts and earlier turns."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import logix_clarifier_uses_what_is_already_known as p

MAP = (
	'<bpmn:serviceTask id="clarify" aiUserPrompt="Workflow states: x&#10;' + p.ANCHOR + '"></bpmn:serviceTask>'
	'<bpmn:serviceTask id="write_script" aiUserPrompt="' + p.ANCHOR + '"></bpmn:serviceTask>'
)


class TestLogixClarifierUsesWhatIsAlreadyKnown(FrappeTestCase):
	def test_only_the_clarify_prompt_gains_the_known_block_once(self):
		xml = p.clarify(MAP)
		self.assertEqual(xml.count(p.KNOWN_BLOCK), 1)
		self.assertLess(xml.index(p.KNOWN_BLOCK), xml.index(p.ANCHOR))
		self.assertEqual(p.clarify(xml), xml)

	def test_a_map_without_a_clarify_step_is_unchanged(self):
		self.assertEqual(p.clarify("<bpmn:definitions/>"), "<bpmn:definitions/>")

	def test_the_rule_is_added_once(self):
		prompt = p.system_prompt("Rules:\n- One question only.\n- Keep it short.")
		self.assertIn("never ask the same question twice", prompt)
		self.assertEqual(p.system_prompt(prompt), prompt)


class TestKnownFactsEvalCase(FrappeTestCase):
	def test_the_case_replays_the_answer_the_agent_must_not_ask_for(self):
		from processa.patches.v1_0 import add_logix_known_facts_eval_case as c

		self.assertEqual(c.CONTEXT["conversation_messages"][-1]["text"], "Move it to Approved.")
		self.assertIn("Overtime Request", c.CONTEXT["process_context"]["doctype"])
