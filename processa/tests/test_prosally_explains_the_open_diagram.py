# Copyright (c) 2026, one-fm and contributors
"""ProsAlly explains the open diagram, and says so when it cannot read it."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_explains_the_open_diagram as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

HEAD = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d"><bpmn:process id="p">'
)
TAIL = "</bpmn:process></bpmn:definitions>"
REVIEW = '<bpmn:userTask id="review" name="Review loan application"/>'
TIMER = '<bpmn:boundaryEvent id="t" attachedToRef="review"><bpmn:timerEventDefinition/></bpmn:boundaryEvent>'


class TestProsallyExplainsTheOpenDiagram(FrappeTestCase):
	def setUp(self):
		self.stage = import_script("ProsAlly: Lib Stage Replies")
		functions = (DATA / fix.FUNCTIONS).read_text()
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(functions, self.stage.__dict__)

	def explain(self, xml, diagram_name="Loan Management"):
		maps = import_script("ProsAlly: Lib Map XML")
		return self.stage.explain_about(xml, diagram_name, maps.xml_to_ir)

	def test_an_open_diagram_is_explained_from_its_steps(self):
		reply, about = self.explain(HEAD + REVIEW + TAIL)

		self.assertEqual(reply, "")
		self.assertIn("Review loan application", about)
		self.assertIn("name the steps you checked", about)

	def test_timers_reach_the_explainer(self):
		_reply, about = self.explain(HEAD + REVIEW + TIMER + TAIL)

		self.assertIn("timerEventDefinition", about)

	def test_a_diagram_that_cannot_be_read_is_never_called_missing(self):
		for xml in ("", "<bpmn:definitions"):
			reply, about = self.explain(xml)

			self.assertIn("could not read", reply)
			self.assertNotIn("no diagram", reply.lower())
			self.assertEqual(about, "")

	def test_an_empty_canvas_has_no_diagram_yet(self):
		start = '<bpmn:startEvent id="s"/>'
		for xml, name in ((HEAD + start + TAIL, "Loan Management"), ("", "")):
			self.assertIn("no diagram yet", self.explain(xml, name)[0])
