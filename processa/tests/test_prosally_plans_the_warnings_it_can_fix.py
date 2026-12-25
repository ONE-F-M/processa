# Copyright (c) 2026, one-fm and contributors
"""Beside other edits, fixable warnings are planned and line fixes are never promised."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_keeps_the_edits_beside_a_lint_request as first
from processa.patches.v1_0 import prosally_plans_the_warnings_it_can_fix as patch
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_reads_a_brief_as_a_brief import CONTEXT_EDITS as BRIEF_EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits


def library() -> dict:
	namespace = {"frappe": frappe}
	brief = with_edits((DATA / "prosally_lib_context.py").read_text(), BRIEF_EDITS)
	added = with_edits(patch.SEARCH, patch.CONTEXT_EDITS)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(
		"\n\n".join((brief, first.LINT_ALSO_ASKED, added.removesuffix(patch.SEARCH))),
		namespace,
	)
	return namespace


context = library()

FOUND = {"fix": [{"id": "g", "owner": ""}, {"id": "b", "owner": "sub"}]}


class TestFixableWarningsBesideEdits(FrappeTestCase):
	def _beside(self, request: str, scope_id: str = "") -> list:
		return [f["id"] for f in context["findings_beside_edits"](request, FOUND, scope_id)]

	def test_a_general_remark_plans_the_fixable_findings_of_the_place_edited(self):
		request = "Add a step after Review, and fix the warning too."
		self.assertEqual(self._beside(request), ["g"])
		self.assertEqual(self._beside(request, "sub"), ["b"])

	def test_a_remark_about_crossing_lines_plans_no_other_fix(self):
		self.assertEqual(self._beside("Add a step. Also fix the crossing-edge warning if you can."), [])

	def test_the_model_is_not_shown_the_remark(self):
		asked = context["without_lint_request"]("Add a step. Also fix the crossing-edge warning if you can.")
		self.assertNotIn("crossing", asked)
		self.assertIn("Add a step", asked)

	def test_a_promise_about_crossing_lines_is_removed_from_the_summary(self):
		summary = {
			"intro": "I'll add a step. Then I'll tidy the crossing line.",
			"steps": ["Add a step after Review", "Address the reported crossing lines between the listed steps"],
		}
		kept = context["without_line_promises"](summary)
		self.assertEqual(kept["intro"], "I'll add a step.")
		self.assertEqual(kept["steps"], ["Add a step after Review"])

	def test_each_edit_finds_its_anchor_once(self):
		classify = "".join(anchor for anchor, _ in patch.CLASSIFY_EDITS)
		self.assertIn("_asked", with_edits(classify, patch.CLASSIFY_EDITS))
		self.assertIn("mixed_lint_request(", with_edits(patch.GHOST, patch.MODIFY_EDITS))
