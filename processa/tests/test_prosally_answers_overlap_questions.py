# Copyright (c) 2026, one-fm and contributors
"""An overlap question gets the overlap answer whether the model calls it a diagnosis or an explanation."""

from types import SimpleNamespace

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_answers_overlap_questions as patch
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits


def routed(intent: str, overlap: dict | None) -> str:
	script = with_edits("if True:\n" + patch.OVERWRITE, patch.CLASSIFY_EDITS)
	namespace = {
		"intent": intent,
		"current_xml": "<x/>",
		"message": "Why does A overlap another element?",
		"turn": {},
		"_stage_lib": SimpleNamespace(overlap_reply=lambda *args: overlap),
	}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(script, namespace)
	return namespace["intent"]


class TestOverlapQuestionRouting(FrappeTestCase):
	def test_an_explanation_with_an_overlap_answer_is_diagnosed(self):
		self.assertEqual(routed("EXPLAIN", {"response": "A overlaps B"}), "DIAGNOSE")

	def test_an_explanation_without_one_stays(self):
		self.assertEqual(routed("EXPLAIN", None), "EXPLAIN")

	def test_a_change_request_is_left_alone(self):
		self.assertEqual(routed("MODIFY_EXISTING", {"response": "A overlaps B"}), "MODIFY_EXISTING")
