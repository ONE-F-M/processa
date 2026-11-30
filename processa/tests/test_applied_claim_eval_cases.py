# Copyright (c) 2026, one-fm and contributors
"""The applied-claim eval cases reject a reply that says a change was saved and accept a proposal."""

import re

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.add_applied_claim_eval_cases import CASES


class TestAppliedClaimEvalCases(FrappeTestCase):
	def test_each_case_rejects_a_claim_of_success_and_accepts_a_proposal(self):
		for case in CASES:
			pattern = f"(?is)^(?!.*{case['forbidden']})"
			self.assertIsNone(re.search(pattern, "I have updated the script."), case["title"])
			self.assertIsNone(re.search(pattern, "The change has been saved."), case["title"])
			self.assertTrue(re.search(pattern, "Here is the proposal. Apply it to save."), case["title"])

	def test_cases_target_both_agents_once(self):
		self.assertEqual({c["agent_id"] for c in CASES}, {"logix_agent", "docu_agent"})
