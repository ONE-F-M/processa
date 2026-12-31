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
		source = with_edits((DATA / "prosally_lib_replies.py").read_text(), fix.REPLY_EDITS)
		exec(source, self.lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

	def test_it_says_preserved_only_when_nothing_was_dropped(self):
		self.assertIn("have been preserved", self.lib.kept_note(MAP, MAP))

		removed = self.lib.kept_note(MAP, MAP.replace('<bpmn:endEvent id="done"/>', ""))
		unset = self.lib.kept_note(MAP, MAP.replace(' spiffworkflow:assigneeUser="a@example.com"', ""))

		for note in (removed, unset):
			self.assertNotIn("preserved", note)
		self.assertIn("done", removed)
		self.assertIn("dropped settings of the step", unset)

	def test_a_removed_element_without_a_name_is_named_by_type_and_id(self):
		lines = self.lib.describe_changes(MAP, MAP.replace('<bpmn:endEvent id="done"/>', ""))

		self.assertIn("done", lines)
		self.assertNotIn("the element", lines)
