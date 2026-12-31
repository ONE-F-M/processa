# Copyright (c) 2026, one-fm and contributors
"""ProsAlly takes comments on its earlier work as feedback and acknowledges them."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_takes_feedback as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script


class TestProsallyTakesFeedback(FrappeTestCase):
	def test_feedback_is_answered_with_an_acknowledgement_and_no_change(self):
		stage = import_script("ProsAlly: Lib Stage Replies")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec((DATA / fix.FUNCTIONS).read_text(), stage.__dict__)

		with patch.object(stage, "complete_sub_prompt", return_value=" Thank you. ") as model:
			output = stage.feedback_output({}, "", "10 lines cross")

		self.assertEqual(output["response"], "Thank you.")
		self.assertEqual(output["options"], [])
		self.assertNotIn("bpmn_xml", output)
		self.assertIn("what you will do differently", model.call_args.kwargs["system"])

	def test_the_classifier_learns_feedback_and_keeps_irrelevant(self):
		prompt = '{"intent": "A|INCOMPLETE|IRRELEVANT"}\\n' + fix.CLASSIFIER_ANCHOR

		edited = with_edits(prompt, fix.CLASSIFIER_EDITS)

		self.assertIn("|FEEDBACK|IRRELEVANT", edited)
		self.assertIn(fix.CLASSIFIER_ANCHOR, edited)
