# Copyright (c) 2026, one-fm and contributors
"""A "do not" line limits a change; it is never read as the change asked for."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_keeps_limits_out_of_the_request as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

XML = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="p">'
	'<bpmn:userTask id="t" name="Close as Resolved"/></bpmn:process></bpmn:definitions>'
)
GHOST = "Closing Note present?"


class TestProsallyKeepsLimitsOutOfTheRequest(FrappeTestCase):
	def setUp(self):
		self.stage = import_script("ProsAlly: Lib Stage Replies")
		functions = (DATA / fix.FUNCTIONS).read_text()
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(functions, self.stage.__dict__)

	def test_a_do_not_line_is_left_out_and_the_edits_stay(self):
		message = "Rename 'Close as Resolved' to 'Close'. Do not re-add any 'Closing Note present?' gateway."

		asked = self.stage.without_limits(message)

		self.assertIn("Rename", asked)
		self.assertNotIn(GHOST, asked)

	def test_an_ask_that_follows_a_limit_in_the_same_sentence_stays(self):
		self.assertEqual(
			self.stage.without_limits("Without moving anything, rename A to B."), "rename A to B."
		)
		self.assertEqual(self.stage.without_limits("Do not touch the lanes, but rename A."), "rename A.")

	def test_a_message_of_limits_only_is_answered_without_an_offer(self):
		output = self.stage.only_limits_output(
			"No, do not add that gateway. Never add 'Closing Note present?'."
		)

		self.assertEqual(output["options"], [])
		self.assertNotIn("add", output["response"].lower())
		self.assertIsNone(self.stage.only_limits_output("Rename A to B. Do not add a gateway."))

	def test_another_part_that_names_a_real_step_is_clear(self):
		both = "(a) rename 'Close as Resolved' (b) remove 'Closing Note present?'"

		self.assertTrue(self.stage.clear_parts_beside(XML, both, GHOST))
		self.assertFalse(
			self.stage.clear_parts_beside(
				XML, "Connect 'Close as Resolved' to 'Closing Note present?'", GHOST
			)
		)
