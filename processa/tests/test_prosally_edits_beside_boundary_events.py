# Copyright (c) 2026, one-fm and contributors
"""A targeted edit on a map with boundary events and data stores changes only what it names."""

import copy
from xml.etree import ElementTree as ET

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_edits_beside_boundary_events as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"


def _shape(element_id, x, y=100):
	return (
		f'<bpmndi:BPMNShape id="{element_id}_di" bpmnElement="{element_id}">'
		f'<dc:Bounds x="{x}" y="{y}" width="100" height="80"/></bpmndi:BPMNShape>'
	)


MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC">'
	'<bpmn:process id="proc" name="Fund" isExecutable="true">'
	'<bpmn:userTask id="review" name="Review"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:userTask>'
	'<bpmn:userTask id="pay" name="Pay"><bpmn:incoming>f1</bpmn:incoming></bpmn:userTask>'
	'<bpmn:boundaryEvent id="late" name="30 days" attachedToRef="review">'
	'<bpmn:outgoing>f2</bpmn:outgoing><bpmn:timerEventDefinition id="t"/></bpmn:boundaryEvent>'
	'<bpmn:endEvent id="closed" name="Closed"><bpmn:incoming>f2</bpmn:incoming></bpmn:endEvent>'
	'<bpmn:dataStoreReference id="ledger" name="Ledger"/>'
	'<bpmn:sequenceFlow id="f1" sourceRef="review" targetRef="pay"/>'
	'<bpmn:sequenceFlow id="f2" sourceRef="late" targetRef="closed"/>'
	'</bpmn:process><bpmndi:BPMNDiagram id="d"><bpmndi:BPMNPlane id="p" bpmnElement="proc">'
	+ _shape("review", 100)
	+ _shape("pay", 300)
	+ _shape("late", 150, 160)
	+ _shape("closed", 150, 300)
	+ "</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"
)


class TestProsallyEditsBesideBoundaryEvents(FrappeTestCase):
	def setUp(self):
		self.lib = import_script("ProsAlly: Lib Map XML")
		source = (DATA / fix.FUNCTIONS).read_text()
		exec(
			source, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		self.before = self.lib.ir_beside_fixed_elements(MAP)

	def test_a_new_step_leaves_boundary_events_data_stores_and_ids_as_they_are(self):
		after = copy.deepcopy(self.before)
		after["nodes"].append({"id": "log", "type": "scriptTask", "name": "Log decision"})
		after["flows"][0]["to"] = "log"
		after["flows"].append({"id": "f3", "from": "log", "to": "pay"})

		xml, problem = self.lib.write_edit(MAP, self.before, after)

		self.assertEqual(problem, "")
		old = {e.get("id"): e for e in ET.fromstring(MAP).iter() if e.get("id")}
		new = {e.get("id"): e for e in ET.fromstring(xml).iter() if e.get("id")}
		self.assertEqual(set(old) - set(new), set())
		for element_id in ("proc", "late", "t", "ledger", "f2"):
			self.assertEqual(new[element_id].tag, old[element_id].tag)
			self.assertEqual(new[element_id].attrib, old[element_id].attrib)
		self.assertEqual(new["f1"].get("targetRef"), "log")
		self.assertEqual(new["log"].findtext(BPMN + "incoming"), "f1")
		self.assertEqual(new["pay"].findtext(BPMN + "incoming"), "f3")
		self.assertIn("log_di", new)

	def test_a_new_step_with_no_way_in_is_refused(self):
		after = copy.deepcopy(self.before)
		after["nodes"].append({"id": "log", "type": "scriptTask", "name": "Log decision"})

		xml, problem = self.lib.write_edit(MAP, self.before, after)

		self.assertIsNone(xml)
		self.assertIn("no way into it", problem)

	def test_removing_the_step_a_boundary_event_sits_on_is_refused(self):
		after = copy.deepcopy(self.before)
		after["nodes"] = [n for n in after["nodes"] if n["id"] != "review"]
		after["flows"] = [f for f in after["flows"] if f["from"] != "review"]

		xml, problem = self.lib.write_edit(MAP, self.before, after)

		self.assertIsNone(xml)
		self.assertIn("still attached", problem)

	def test_a_map_blocked_by_something_else_takes_the_usual_path(self):
		other = MAP.replace("dataStoreReference", "textAnnotation").replace("boundaryEvent", "complexGateway")

		self.assertIsNone(self.lib.ir_beside_fixed_elements(other))
