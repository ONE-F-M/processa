# Copyright (c) 2026, one-fm and contributors
"""ProsAlly adds a sticky note as a comment on the map, not as a step."""

from xml.etree import ElementTree as ET

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_adds_sticky_notes as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
XML = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC">'
	'<bpmn:process id="p"><bpmn:userTask id="a" name="Pay by cheque or bank transfer"/></bpmn:process>'
	'<bpmndi:BPMNDiagram id="d"><bpmndi:BPMNPlane id="l" bpmnElement="p">'
	'<bpmndi:BPMNShape id="a_di" bpmnElement="a"><dc:Bounds x="100" y="100" width="100" height="80" />'
	"</bpmndi:BPMNShape></bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"
)
NOTE = {"op": "add_note", "on": "pay by cheque or bank transfer", "text": "Check the IBAN <first>"}


def notes_lib():
	lib = import_script("ProsAlly: Lib Map XML")
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec((DATA / fix.FUNCTIONS).read_text(), lib.__dict__)
	return lib


class TestProsallyAddsStickyNotes(FrappeTestCase):
	def test_a_note_is_drawn_beside_the_step_and_nothing_else_changes(self):
		xml, said = notes_lib().add_notes(XML, [NOTE])

		process = ET.fromstring(xml).find(BPMN + "process")
		self.assertEqual([e.tag.removeprefix(BPMN) for e in process], ["userTask", "textAnnotation"])
		self.assertEqual(process[1][0].text, "Check the IBAN <first>")
		self.assertIn('y="0" width="160"', xml)
		self.assertIn('next to "Pay by cheque or bank transfer"', said[0])

	def test_a_note_for_a_step_that_is_not_there_is_not_added(self):
		xml, said = notes_lib().add_notes(XML, [{"on": "Archive", "text": "x"}])

		self.assertEqual(xml, XML)
		self.assertIn("did not add the note", said[0])

	def test_a_redrawn_map_keeps_the_note_and_its_place(self):
		noted = notes_lib().add_notes(XML, [NOTE])[0]
		written = {}
		scope = {
			"get_turn": lambda name: {"current_xml": noted},
			"context_docname": "x",
			"import_script": lambda name: notes_lib(),
			"update_turn": lambda conversation, **kwargs: written.update(kwargs),
		}
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(fix.GENERATE_EDITS[0][1], scope)

		scope["update_turn"]("x", output={"bpmn_xml": XML})

		self.assertIn("Check the IBAN", written["output"]["bpmn_xml"])
		self.assertIn('y="0" width="160"', written["output"]["bpmn_xml"])
		self.assertEqual(notes_lib().keep_notes(noted, noted), noted)
