# Copyright (c) 2026, one-fm and contributors
"""ProsAlly answers a request for ideas with concrete steps, owners and changes, using company documents."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_gives_concrete_advice as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

XML = (
	'<bpmn:lane id="l" name="HR Officer"><bpmn:flowNodeRef>a</bpmn:flowNodeRef></bpmn:lane>'
	'<bpmn:userTask id="a" name="Check EWF balance"/><bpmn:userTask id="b" name="Pay"/>'
)
ASK = "Suggest three ways to simplify this process"


class TestProsallyGivesConcreteAdvice(FrappeTestCase):
	def setUp(self):
		self.ctx = import_script("ProsAlly: Lib Context")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec((DATA / fix.FUNCTIONS).read_text(), self.ctx.__dict__)

	def test_an_advice_question_brings_owners_documents_and_rules(self):
		found = {"results": [{"title": "EWF guide", "excerpt": "Balance checking is now manual."}]}
		with patch.object(self.ctx, "search_dms_for_turn", return_value=found) as search:
			added = self.ctx.advice_context("c", ASK, "EWF", XML)

		search.assert_called_once()
		self.assertIn("- Check EWF balance: HR Officer", added)
		self.assertIn("- Pay: nobody is assigned", added)
		self.assertIn("EWF guide: Balance checking is now manual.", added)
		self.assertIn("Leave out any idea", added)

	def test_a_plain_question_searches_nothing(self):
		with patch.object(self.ctx, "search_dms_for_turn") as search:
			self.assertEqual(self.ctx.advice_context("c", "Who approves the payment?", "EWF", XML), "")

		search.assert_not_called()

	def test_documents_the_person_cannot_read_are_said_to_be_unchecked(self):
		with patch.object(self.ctx, "search_dms_for_turn", side_effect=frappe.PermissionError):
			added = self.ctx.advice_context("c", ASK, "EWF", XML)

		self.assertIn("no document was checked", added)
