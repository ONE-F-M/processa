# Copyright (c) 2026, one-fm and contributors
"""ProsAlly's flow rules say when a sequence flow is labelled and keep the gateway condition rules."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_labels_only_meaningful_flows as patch
from processa.patches.v1_0 import prosally_stage_skills as stage_skills


def _body() -> str:
	return frappe.db.get_value("AI Skill", stage_skills.NODE_FLOW_SKILL, "body")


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
