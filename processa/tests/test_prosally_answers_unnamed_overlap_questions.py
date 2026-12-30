# Copyright (c) 2026, one-fm and contributors
"""An overlap question is answered whether or not it names a shape."""

from types import ModuleType, SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_answers_unnamed_overlap_questions as patch
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_answers_overlap_questions import CLASSIFY_EDITS, OVERWRITE
from processa.patches.v1_0.prosally_names_the_overlapping_elements import EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.test_prosally_names_the_overlapping_elements import FLAGGED, diagram

QUESTION = "Two shapes look like they overlap. Which do I move?"

library = ModuleType("prosally_lib_stage_replies")
library.frappe = frappe
source = with_edits((DATA / "prosally_lib_stage_replies.py").read_text(), EDITS)
# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
exec(with_edits(source, ((patch.NOTHING_NAMED, patch.NOTHING_OVERLAPS),)), library.__dict__)


def routed(intent: str, xml: str, message: str, findings: list) -> str:
	script = with_edits("if True:\n" + OVERWRITE, CLASSIFY_EDITS)
	namespace = {
		"intent": intent,
		"current_xml": xml,
		"message": message,
		"turn": {"lint_issues": findings},
		"_stage_lib": SimpleNamespace(overlap_reply=library.overlap_reply),
	}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(with_edits(script, ((patch.EXPLAIN_ONLY, patch.ALSO_REFUSED),)), namespace)
	return namespace["intent"]


class TestUnnamedOverlapQuestion(FrappeTestCase):
	def test_a_refused_question_about_a_flagged_overlap_is_diagnosed(self):
		self.assertEqual(routed("IRRELEVANT", diagram(50), QUESTION, FLAGGED), "DIAGNOSE")
		reply = library.overlap_reply(diagram(50), QUESTION, FLAGGED)["response"]
		self.assertIn('"Book Shift" overlaps "Notify Employee"', reply)

	def test_a_clean_diagram_is_said_to_have_no_overlap(self):
		reply = library.overlap_reply(diagram(300), QUESTION, [])["response"]
		self.assertIn("no overlapping shapes", reply)

	def test_an_unrelated_refusal_stays(self):
		self.assertEqual(routed("IRRELEVANT", diagram(50), "What is the weather?", FLAGGED), "IRRELEVANT")
