# Copyright (c) 2026, one-fm and contributors
"""ProsAlly asks whether a new process is executable until the person has said."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_never_assumes_the_kind as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script


class TestProsallyNeverAssumesTheKind(FrappeTestCase):
	def test_only_the_persons_own_words_state_the_kind(self):
		stage = import_script("ProsAlly: Lib Stage Replies")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec((DATA / fix.FUNCTIONS).read_text(), stage.__dict__)

		for text in (
			"Executable",
			"non-executable",
			"a guide people follow",
			"make it an executable process",
		):
			self.assertTrue(stage.kind_stated([text]), text)
		brief = "The system checks the balance, assigns the HR Officer and updates the record automatically."
		self.assertFalse(stage.kind_stated([brief, "", None]))

	def test_a_draw_without_a_kind_becomes_a_question(self):
		script = '    if no_draw and intent in (_ACTION_INTENTS | {"RELAYOUT", "TASKS_TO_NONE"}):\n'

		edited = with_edits(script, fix.CLASSIFY_EDITS)

		self.assertIn('intent = "INCOMPLETE"', edited)
		self.assertLess(edited.index("kind_stated"), edited.index("if no_draw"))
