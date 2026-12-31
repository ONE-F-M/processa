# Copyright (c) 2026, one-fm and contributors
"""ProsAlly checks the diagram before it calls a request a re-layout."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_checks_the_canvas_before_layout as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script

XML = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="p">'
	'<bpmn:userTask id="a" name="Review request"/><bpmn:endEvent id="e"/></bpmn:process></bpmn:definitions>'
)


class TestProsallyChecksTheCanvasBeforeLayout(FrappeTestCase):
	def test_the_classifier_is_told_what_is_on_the_diagram(self):
		stage = import_script("ProsAlly: Lib Stage Replies")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec((DATA / fix.FUNCTIONS).read_text(), stage.__dict__)

		self.assertIn('"Review request"', stage.canvas_note(XML))
		self.assertEqual(stage.canvas_note(""), "")

	def test_a_layout_request_naming_a_discarded_step_is_held_back(self):
		script = (
			'    _parts.append("User message: " + _asked)\n'
			"    if named_ghost and intent in _ACTION_INTENTS:\n"
		)

		edited = with_edits(script, fix.CLASSIFY_EDITS)

		self.assertIn('if named_ghost and intent in (_ACTION_INTENTS | {"RELAYOUT"}):', edited)
		self.assertLess(edited.index("canvas_note"), edited.index("User message"))
