# Copyright (c) 2026, one-fm and contributors
"""A lint remark beside other changes does not make the message a lint fix only."""

from frappe.tests.utils import FrappeTestCase

from processa.tests.library import library

lint_only = library("prosally_lib_context.py").lint_only


class TestMixedLintRequest(FrappeTestCase):
	def test_other_changes_beside_a_lint_remark_are_not_lint_only(self):
		for text in (
			"Add the appointment type to the documentation. Also fix the crossing-edge warning if you can.",
			"Add a step after Review and fix the warnings",
			"Add timer.\\nfix the errors",
			"<p>Rename Review to Check</p><p>Fix the warnings</p>",
		):
			self.assertFalse(lint_only([text]), text)

	def test_a_request_for_lint_fixes_alone_is_lint_only(self):
		for text in ("Fix the linting issues", "Please fix the errors and warnings. Thanks!"):
			self.assertTrue(lint_only([text]), text)
		self.assertTrue(lint_only(["Yes, proceed", "fix the warnings"]))
