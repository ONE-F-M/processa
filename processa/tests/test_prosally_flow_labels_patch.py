# Copyright (c) 2026, one-fm and contributors
"""ProsAlly's flow rules say when a sequence flow is labelled and keep the gateway condition rules."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_labels_only_meaningful_flows as patch
from processa.patches.v1_0 import prosally_stage_skills as stage_skills
from processa.patches.v1_0 import seed_agent_prompts

TEST_CONFIG = "_Test ProsAlly Flow Labels"


def _body() -> str:
	return frappe.db.get_value("AI Skill", stage_skills.NODE_FLOW_SKILL, "body")


def _flow_lines(text: str) -> list[str]:
	return [line for line in text.splitlines() if '"from":' in line and '"to":' in line]


class TestProsAllyFlowLabels(FrappeTestCase):
	def setUp(self):
		stage_skills._upsert_skill(stage_skills.SKILLS[0])

	def test_the_skill_says_when_a_flow_is_and_is_not_labelled(self):
		patch.execute()
		body = _body()
		self.assertIn(patch.LABEL_HEADING, body)
		self.assertIn("exclusiveGateway or inclusiveGateway", body)
		self.assertIn("between consecutive tasks or events", body)
		self.assertIn("into a joining gateway", body)

	def test_the_skill_says_where_a_rework_loop_is_labelled(self):
		patch.execute()
		body = _body()
		self.assertIn("the label goes on the gateway branch that sends the work back", body)
		self.assertIn("returns from the rework step into the joining gateway has no name", body)

	def test_the_gateway_condition_rules_are_kept(self):
		patch.execute()
		body = _body()
		self.assertIn('"condition": "approved == true"', body)
		self.assertIn('"name": "Rejected", "default": true', body)
		self.assertIn('Keep the "condition" and "default"', body)

	def test_running_twice_adds_the_section_once(self):
		patch.execute()
		patch.execute()
		self.assertEqual(_body().count(patch.LABEL_HEADING), 1)

	def test_a_site_without_the_skill_is_left_alone(self):
		frappe.delete_doc("AI Skill", stage_skills.NODE_FLOW_SKILL, force=True)
		patch.execute()
		self.assertFalse(frappe.db.exists("AI Skill", stage_skills.NODE_FLOW_SKILL))


class TestProsAllyGeneratorExample(FrappeTestCase):
	"""The generator's worked example names only the gateway branches; stage prompts agree on rework loops."""

	def _sub_prompt(self, sub_agent_id: str, text: str) -> str:
		row = frappe.get_doc(
			{
				"doctype": "AI Agent Sub Prompt",
				"parent": TEST_CONFIG,
				"parenttype": "AI Agent Configuration",
				"parentfield": "sub_prompts",
				"sub_agent_id": sub_agent_id,
				"prompt_text": text,
			}
		)
		row.db_insert()
		return row.name

	def _text(self, row_name: str) -> str:
		return frappe.db.get_value("AI Agent Sub Prompt", row_name, "prompt_text")

	def test_the_seeded_example_keeps_names_only_on_the_gateway_branches(self):
		row = self._sub_prompt("process_generator", seed_agent_prompts._PA_PROCESS_GENERATOR)
		patch._edit_sub_prompt(TEST_CONFIG, "process_generator", patch.STAGE_EDITS["process_generator"])
		text = self._text(row)
		self.assertIn(patch.EXAMPLE_UNLABELLED, text)
		named = [line for line in _flow_lines(patch.EXAMPLE_UNLABELLED) if '"name"' in line]
		self.assertEqual(len(named), 2)
		self.assertTrue(all('"from": "gw_decision"' in line for line in named))
		for label in ("Begin", "Submitted", "Decided", "Done"):
			self.assertNotIn(f'"name": "{label}"', text)
		# The gateway examples further down the prompt keep their names.
		self.assertIn('"name": "Approved",  "condition": "approved == true"', text)
		self.assertIn('"name": "Low",     "default": true', text)

	def test_the_rework_rule_on_each_stage_prompt_agrees_with_the_skill(self):
		rule = (
			"=== ARROW LABELS ===\nLabel only gateway outcomes and rework loops. An arrow between two steps has no name.\n"
			'      "name": "Only on a gateway outcome or a rework loop; leave every other arrow unnamed",\n'
		)
		rows = {sub: self._sub_prompt(sub, rule) for sub in patch.STAGE_EDITS}
		for sub, edits in patch.STAGE_EDITS.items():
			patch._edit_sub_prompt(TEST_CONFIG, sub, edits)
		for row in rows.values():
			text = self._text(row)
			self.assertIn(patch.REWORK_RULE_NEW, text)
			self.assertNotIn(patch.REWORK_RULE_OLD, text)
			self.assertIn(f'"name": "{patch.SCHEMA_NAME_NEW}",', text)
			self.assertNotIn(patch.SCHEMA_NAME_OLD, text)
			self.assertIn("An arrow between two steps has no name.", text)

	def test_the_seeded_stage_prompts_get_the_arrow_labels_rule(self):
		seeded = {
			"process_generator": seed_agent_prompts._PA_PROCESS_GENERATOR,
			"modifier": seed_agent_prompts._PA_MODIFIER,
		}
		rows = {sub: self._sub_prompt(sub, seeded[sub]) for sub in patch.STAGE_EDITS}
		for sub, edits in patch.STAGE_EDITS.items():
			patch._edit_sub_prompt(TEST_CONFIG, sub, edits)
		for row in rows.values():
			text = self._text(row)
			self.assertNotIn(patch.SCHEMA_NAME_SEEDED, text)
			self.assertIn(f'"name": "{patch.SCHEMA_NAME_NEW}",', text)
			self.assertEqual(text.count(patch.ARROW_LABELS_HEADING), 1)
			self.assertTrue(text.endswith(patch.ARROW_LABELS_SECTION))

	def test_a_prompt_that_has_the_rule_does_not_get_it_twice(self):
		rule = "=== ARROW LABELS ===\nLabel only gateway outcomes and rework loops.\n"
		row = self._sub_prompt("modifier", rule)
		patch._edit_sub_prompt(TEST_CONFIG, "modifier", patch.STAGE_EDITS["modifier"])
		self.assertEqual(self._text(row).count(patch.ARROW_LABELS_HEADING), 1)

	def test_a_prompt_edited_by_hand_keeps_its_text(self):
		text = 'Custom prompt\n    { "from": "start", "to": "task_fill" },\n'
		row = self._sub_prompt("process_generator", text)
		patch._edit_sub_prompt(TEST_CONFIG, "process_generator", patch.STAGE_EDITS["process_generator"])
		self.assertEqual(self._text(row), text.rstrip("\n") + "\n\n" + patch.ARROW_LABELS_SECTION)

	def test_an_empty_prompt_is_left_empty(self):
		row = self._sub_prompt("modifier", "")
		patch._edit_sub_prompt(TEST_CONFIG, "modifier", patch.STAGE_EDITS["modifier"])
		self.assertFalse(self._text(row))

	def test_running_twice_changes_nothing_more(self):
		seeded = {
			"process_generator": seed_agent_prompts._PA_PROCESS_GENERATOR,
			"modifier": seed_agent_prompts._PA_MODIFIER,
		}
		for sub, edits in patch.STAGE_EDITS.items():
			row = self._sub_prompt(sub, seeded[sub])
			patch._edit_sub_prompt(TEST_CONFIG, sub, edits)
			once = self._text(row)
			patch._edit_sub_prompt(TEST_CONFIG, sub, edits)
			self.assertEqual(self._text(row), once)
