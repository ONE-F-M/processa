# Copyright (c) 2026, one-fm and contributors
"""A process brief that mentions problems is not a request to fix lint findings."""

from frappe.tests.utils import FrappeTestCase

from processa.tests.library import library

lint_fix_requested = library("prosally_lib_context.py").lint_fix_requested


class TestLintRequestInABrief(FrappeTestCase):
	def test_a_brief_that_mentions_correcting_problems_is_not_a_lint_request(self):
		brief = "Roles:\n- Employee: the person inspected; must cooperate and correct problems\n- Manager"
		self.assertFalse(lint_fix_requested([brief]))
		self.assertFalse(lint_fix_requested(["The checker must record findings and resolve the issues."]))

	def test_a_request_on_its_own_line_or_after_a_comma_is_still_one(self):
		for text in (
			"Here is the map\nfix the warnings",
			"<p>Looks wrong</p><p>Please fix the errors</p>",
			"In this sub-process, fix the warnings",
			"Can you please help me fix the validation problems",
		):
			self.assertTrue(lint_fix_requested([text]), text)
