# Copyright (c) 2026, one-fm and contributors
"""A brief that mentions other processes is not a links review, and a map not yet activated is still read."""

from types import ModuleType
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_reads_a_brief_as_a_brief import CONTEXT_EDITS, REPLY_EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits


def patched(data_file: str, edits: tuple) -> ModuleType:
	"""The library in data_file with the patch's edits applied."""
	module = ModuleType(data_file.removesuffix(".py"))
	module.frappe = frappe
	code = with_edits((DATA / data_file).read_text(), edits)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(code, module.__dict__)
	return module


context = patched("prosally_lib_context.py", CONTEXT_EDITS)
asks_for_links_review = patched("prosally_lib_replies.py", REPLY_EDITS).asks_for_links_review
lint_fix_requested = context.lint_fix_requested


class TestBriefIsNotALinksReview(FrappeTestCase):
	def test_a_brief_saying_there_are_no_cross_process_messages_is_not_a_review(self):
		brief = (
			"A. HEADER\nProcess: Expiry Reminder\n2. System holds the message throws.\n"
			"- No call activities or cross-process signals/messages in this process."
		)
		self.assertFalse(asks_for_links_review(brief))

	def test_a_question_after_a_comma_is_still_a_review(self):
		self.assertTrue(asks_for_links_review("In this map, check the signals against related maps."))


class TestOpenMap(FrappeTestCase):
	def _read(self, *maps):
		rows = [frappe._dict(name=name, is_active=active) for name, active in maps]
		with patch("frappe.get_all", return_value=rows):
			return context._open_map({"process_name": "P"})

	def test_the_only_map_of_a_process_is_read_before_it_is_activated(self):
		self.assertEqual(self._read(("P - v1", 0)), "P - v1")

	def test_the_active_map_wins_and_two_inactive_maps_are_not_guessed(self):
		self.assertEqual(self._read(("P - v2", 1), ("P - v1", 0)), "P - v2")
		self.assertEqual(self._read(("P - v2", 0), ("P - v1", 0)), "")

	def test_the_diagram_name_is_used_as_sent(self):
		self.assertEqual(context._open_map({"diagram_name": "P - v3", "process_name": "P"}), "P - v3")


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
