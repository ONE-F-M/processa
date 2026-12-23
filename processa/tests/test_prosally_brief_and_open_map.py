# Copyright (c) 2026, one-fm and contributors
"""A brief that mentions other processes is not a links review, and a map not yet activated is still read."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.prosally import tools_links
from processa.tests.library import library

asks_for_links_review = library("prosally_lib_replies.py").asks_for_links_review
OPEN_MAP = (library("prosally_lib_context.py")._open_map, tools_links._open_map)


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
			return [open_map({"process_name": "P"}) for open_map in OPEN_MAP]

	def test_the_only_map_of_a_process_is_read_before_it_is_activated(self):
		self.assertEqual(self._read(("P - v1", 0)), ["P - v1", "P - v1"])

	def test_the_active_map_wins_and_two_inactive_maps_are_not_guessed(self):
		self.assertEqual(self._read(("P - v2", 1), ("P - v1", 0)), ["P - v2", "P - v2"])
		self.assertEqual(self._read(("P - v2", 0), ("P - v1", 0)), ["", ""])

	def test_the_diagram_name_is_used_as_sent(self):
		for open_map in OPEN_MAP:
			self.assertEqual(open_map({"diagram_name": "P - v3", "process_name": "P"}), "P - v3")
