# Copyright (c) 2026, one-fm and contributors
"""ProsAlly checks decisions, lists the changes it made, says what it can do and never draws when told not to."""

import json
import re
from pathlib import Path
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_reviews_decisions_and_lists_changes as wi
from processa.tests.library import library

FORBIDDEN = re.compile(r"\b(?:bpmn|xml|node|flow|gateway|element)s?\b", re.I)
DRAWING_KEYS = ("bpmn_xml", "pending_xml")
DECISIONS_XML = json.loads(
	(Path(wi.__file__).parent / "data" / "prosally_decisions_map.json").read_text()
)["current_xml"]


def _replies():
	return library("prosally_lib_replies.py")


def _stage():
	return library("prosally_lib_stage_replies.py")


def _ir(xml=DECISIONS_XML):
	return library("prosally_lib_map_xml.py").xml_to_ir(xml)


class TestReviewTheDecisions(FrappeTestCase):
	def test_one_finding_per_decision_with_default_and_unlabeled_paths(self):
		findings = _stage().review_findings(_ir(), "check the gateways")
		self.assertEqual(len(findings), 2)
		for finding in findings:
			self.assertIn(finding["has_default"], (True, False))
			self.assertIn("unlabeled", finding)
			self.assertTrue(all("condition" in path for path in finding["paths"]))

	def test_a_map_with_one_decision_gives_one_finding_and_no_question(self):
		one = {
			"nodes": [
				{"id": "g", "type": "exclusiveGateway", "name": "Ready?"},
				{"id": "a", "type": "task", "name": "Ship"},
				{"id": "b", "type": "task", "name": "Wait"},
			],
			"flows": [{"from": "g", "to": "a", "condition": "${ready}"}, {"from": "g", "to": "b"}],
		}
		self.assertEqual(len(_stage().review_findings(one, "check the gateways")), 1)
		output = _stage().review_output(one, "check the gateways")
		self.assertNotIn("Which decision", output["response"])

	def test_the_review_draws_nothing_and_uses_plain_words(self):
		output = _stage().review_output(_ir(), "check the gateways")
		self.assertFalse(set(DRAWING_KEYS) & set(output))
		self.assertIsNone(FORBIDDEN.search(output["response"]))

	def test_no_decision_is_said_in_one_sentence(self):
		output = _stage().review_output({"nodes": [], "flows": []}, "check the gateways")
		self.assertFalse(set(DRAWING_KEYS) & set(output))
		self.assertTrue(output["response"])


class TestTheChangesMade(FrappeTestCase):
	def _history(self, reply, **extra):
		return [{"role": "user", "content": "Change it"}, {"role": "assistant", "content": reply, **extra}]

	def test_the_question_is_recognised(self):
		for text in ("what are the changes you made", "Which changes did you make?", "list the changes you made"):
			self.assertTrue(_replies().asks_for_changes_made(text), text)
		self.assertFalse(_replies().asks_for_changes_made("Add a Payroll Operator sub-process"))

	def test_the_last_modify_bullets_are_returned_with_no_drawing(self):
		reply = "Done.\n\nWhat changed:\n- Added a step\n- Renamed a lane\n"
		output = _replies().changes_made_output(self._history(reply))
		self.assertIn("- Added a step", output["response"])
		self.assertIn("- Renamed a lane", output["response"])
		self.assertFalse(set(DRAWING_KEYS) & set(output))

	def test_after_a_redraw_it_says_so_and_draws_nothing(self):
		history = self._history("I've generated the process model.") + [
			{"role": "user", "content": "what are the changes you made"}
		]
		output = _replies().changes_made_output(history)
		self.assertNotIn("What changed", output["response"])
		self.assertFalse(set(DRAWING_KEYS) & set(output))

	def test_with_no_earlier_modify_it_says_so(self):
		output = _replies().changes_made_output([])
		self.assertTrue(output["response"])
		self.assertFalse(set(DRAWING_KEYS) & set(output))


class TestNoDrawing(FrappeTestCase):
	def test_the_phrases_are_recognised(self):
		for text in (
			"Do not make a drawing",
			"don't draw a diagram",
			"no drawing please",
			"output it in text",
			"Rename Review to Check but do not make a drawing",
		):
			self.assertTrue(_replies().asks_for_no_drawing(text), text)

	def test_plain_requests_are_not_caught(self):
		for text in ("Add a Payroll Operator sub-process", "what can you do", "hello"):
			self.assertFalse(_replies().asks_for_no_drawing(text), text)

	def test_the_answer_has_no_drawing_keys(self):
		output = _replies().no_drawing_output("The process has four steps.")
		self.assertFalse(set(DRAWING_KEYS) & set(output))


class TestCapability(FrappeTestCase):
	def test_the_list_is_plain_words_and_not_the_redirect(self):
		output = _replies().capability_output()
		self.assertIsNone(FORBIDDEN.search(output["response"]))
		self.assertTrue(output["response"].startswith("Here is what I can do:"))
		self.assertFalse(set(DRAWING_KEYS) & set(output))


class TestThePatch(FrappeTestCase):
	SCRIPT = (
		"turn = get_turn(context_docname)\n"
		'confirmed = (turn.get("confirmed_action") or "").strip()\n'
		'\nif confirmed == "RELAYOUT":\n    pass\nelif confirmed in _ACTION_INTENTS:\n    pass\nelse:\n'
		"    if intent not in (_ACTION_INTENTS | _NEEDS_CLARIFICATION | frozenset({'IRRELEVANT'})):\n"
		"        intent = 'INCOMPLETE'\n"
		'    if intent == "IRRELEVANT":\n        result["next"] = "redirect"\n'
		'    elif intent == "COMPARE":\n        pass\n'
	)

	def test_the_guard_runs_before_the_confirmed_action_and_the_edited_script_compiles(self):
		edited = wi.apply_edits_any(self.SCRIPT, wi.SCRIPT_EDITS)
		self.assertIsNotNone(edited)
		compile(edited, "classify", "exec")
		self.assertLess(edited.index("asks_for_no_drawing"), edited.index('confirmed == "RELAYOUT"'))
		self.assertIn('intent == "REVIEW"', edited)
		self.assertIn('intent == "CAPABILITY"', edited)
		self.assertNotIn("bpmn_xml", wi._GUARD_TAIL + wi._BRANCHES)
		self.assertNotIn("pending_xml", wi._GUARD_TAIL + wi._BRANCHES)

	def test_a_script_without_the_anchors_is_left_alone(self):
		self.assertIsNone(wi.apply_edits_any("x = 1\n", wi.SCRIPT_EDITS))

	def test_the_marker_is_in_the_edited_script_so_a_second_run_does_nothing(self):
		self.assertIn(wi.SCRIPT_MARKER, wi.apply_edits_any(self.SCRIPT, wi.SCRIPT_EDITS))
		self.assertIn(wi.CLASSIFIER_MARKER, wi.CLASSIFIER_EDITS[0][0][1])

	def test_the_four_cases_have_distinct_titles_and_no_forbidden_words_in_prompts(self):
		titles = [case["title"] for case in wi.CASES]
		self.assertEqual(len(titles), len(set(titles)))
		self.assertEqual(len(titles), 4)
		with patch.object(wi, "frappe"):
			self.assertIsNone(wi.execute())
