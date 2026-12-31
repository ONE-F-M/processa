# Copyright (c) 2026, one-fm and contributors
"""ProsAlly changes how long a timer on the diagram waits, where it sits."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_changes_a_timer_duration as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

XML = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d"><bpmn:process id="p">'
	'<bpmn:intermediateCatchEvent id="w" name="Wait 30 days"><bpmn:timerEventDefinition id="t">'
	'<bpmn:timeDuration>"P30D"</bpmn:timeDuration></bpmn:timerEventDefinition></bpmn:intermediateCatchEvent>'
	'<bpmn:intermediateCatchEvent id="m" name="Reply"/></bpmn:process></bpmn:definitions>'
)


class TestProsallyChangesATimerDuration(FrappeTestCase):
	def setUp(self):
		self.ir = import_script("ProsAlly: Lib IR")
		self.maps = import_script("ProsAlly: Lib Map XML")
		for library, data_file in ((self.ir, fix.IR_FUNCTIONS), (self.maps, fix.MAP_FUNCTIONS)):
			# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
			exec((DATA / data_file).read_text(), library.__dict__)

	def test_only_a_timer_takes_a_duration(self):
		drawn = XML.replace("</bpmn:definitions>", "<!-- BPMNPlane --></bpmn:definitions>")
		diagram = self.maps.with_durations({"nodes": [{"id": "w"}, {"id": "m"}]}, drawn)

		self.assertEqual(diagram["nodes"][0]["duration"], "P30D")
		self.assertEqual(self.ir._set_duration(diagram, {"id": "w", "duration": "p14d"}), "")
		self.assertEqual(diagram["nodes"][0]["duration"], "P14D")
		self.assertIn("only a timer", self.ir._set_duration(diagram, {"id": "m", "duration": "P14D"}))
		self.assertIn("needs a duration", self.ir._set_duration(diagram, {"id": "w", "duration": "14 days"}))

	def test_the_duration_is_written_to_the_timer(self):
		xml = self.maps.apply_durations(XML, [{"op": "set_duration", "id": "w", "duration": "P14D"}])

		self.assertIn('>"P14D"</bpmn:timeDuration>', xml)
		self.assertNotIn("P30D", xml)

	def test_a_map_with_no_drawing_offers_no_duration_to_change(self):
		diagram = self.maps.with_durations({"nodes": [{"id": "w"}]}, XML)

		self.assertNotIn("duration", diagram["nodes"][0])
