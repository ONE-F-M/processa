# Copyright (c) 2026, one-fm and contributors
"""ProsAlly names what an edit removed, and says everything was kept only when it was."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_reports_what_it_dropped as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script

MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"><bpmn:process id="p">'
	'<bpmn:userTask id="review" name="Review" spiffworkflow:assigneeUser="a@example.com"/>'
	'<bpmn:endEvent id="done"/></bpmn:process></bpmn:definitions>'
)


class TestProsallyReportsWhatItDropped(FrappeTestCase):
	def setUp(self):
		self.lib = import_script("ProsAlly: Lib Replies")
		source = with_edits((DATA / "prosally_lib_replies.py").read_text(), fix.reply_edits())
		exec(
			source, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

	def test_it_says_preserved_only_when_nothing_was_dropped(self):
		self.assertIn("have been preserved", self.lib.kept_note(MAP, MAP))

		removed = self.lib.kept_note(MAP, MAP.replace('<bpmn:endEvent id="done"/>', ""))
		unset = self.lib.kept_note(MAP, MAP.replace(' spiffworkflow:assigneeUser="a@example.com"', ""))

		for note in (removed, unset):
			self.assertNotIn("preserved", note)
		self.assertIn("done", removed)
		self.assertIn("Settings were kept on the step", removed)
		self.assertIn("dropped settings of the step", unset)

	def test_a_removed_element_without_a_name_is_named_by_type_and_id(self):
		lines = self.lib.describe_changes(MAP, MAP.replace('<bpmn:endEvent id="done"/>', ""))

		self.assertIn("done", lines)
		self.assertNotIn("the element", lines)

	def test_each_removal_gives_a_reason_and_skips_what_is_not_a_shape(self):
		before = MAP.replace("<bpmn:process", '<bpmn:message id="m1" name="Loan_Left"/><bpmn:process')
		changes = self.lib.describe_changes(before, MAP.replace('<bpmn:endEvent id="done"/>', ""))

		lines = self.lib.explain_changes(changes, before, "remove the done step")

		self.assertNotIn("Loan_Left", lines)
		self.assertIn("Reason:", lines)

	def test_an_unasked_parallel_split_or_second_step_is_held(self):
		after = MAP.replace(
			'<bpmn:endEvent id="done"/>',
			'<bpmn:endEvent id="done"/><bpmn:parallelGateway id="split"/><bpmn:userTask id="again" name="Review"/>',
		)

		self.assertEqual(len(self.lib.parallel_beside(MAP, after, "add a decision")), 2)
		self.assertEqual(len(self.lib.parallel_beside(MAP, after, "run a second review in parallel")), 1)

	def test_a_request_outside_the_map_is_said_to_be_so(self):
		self.assertIn("System Manager", self.lib.limit_note("Also create the Frappe Workflow record"))
		self.assertEqual(self.lib.limit_note("Add a step to the workflow"), "")
