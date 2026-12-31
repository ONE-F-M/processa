# Copyright (c) 2026, one-fm and contributors
"""ProsAlly gives added steps their own row and says when an edit leaves more crossing lines."""

import re
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_keeps_an_edit_tidy as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script

NAMESPACES = (
	'xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
	'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI"'
)


def shape(key, x, y, width=100, height=80):
	return (
		f'<bpmndi:BPMNShape id="{key}_di" bpmnElement="{key}">'
		f'<dc:Bounds x="{x}" y="{y}" width="{width}" height="{height}" /></bpmndi:BPMNShape>'
	)


def edge(key, *points):
	waypoints = "".join(f'<di:waypoint x="{x}" y="{y}" />' for x, y in points)
	return f'<bpmndi:BPMNEdge id="{key}_di" bpmnElement="{key}">{waypoints}</bpmndi:BPMNEdge>'


def diagram(steps, flows, drawing):
	nodes = "".join(f'<bpmn:userTask id="{key}" name="{key.upper()}"/>' for key in steps)
	links = "".join(f'<bpmn:sequenceFlow id="{f}" sourceRef="{a}" targetRef="{b}"/>' for f, a, b in flows)
	return (
		f'<bpmn:definitions {NAMESPACES}><bpmn:process id="p">{nodes}{links}</bpmn:process>'
		f'<bpmndi:BPMNDiagram id="d"><bpmndi:BPMNPlane id="l" bpmnElement="p">{drawing}'
		"</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"
	)


OLD_FLOWS = [("f1", "a", "b")]
OLD_SHAPES = shape("a", 100, 100) + shape("b", 260, 100)
OLD = diagram(["a", "b"], OLD_FLOWS, OLD_SHAPES + edge("f1", (200, 140), (260, 140)))
NEW = diagram(
	["a", "b", "c", "d"],
	[*OLD_FLOWS, ("f2", "a", "c"), ("f3", "c", "d")],
	OLD_SHAPES
	+ shape("c", 0, 0)
	+ shape("d", 0, 0)
	+ edge("f1", (0, 0))
	+ edge("f2", (0, 0))
	+ edge("f3", (0, 0)),
)


def library():
	lib = import_script("ProsAlly: Lib Map XML")
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec((DATA / fix.FUNCTIONS).read_text(), lib.__dict__)
	source = (DATA / "prosally_lib_map_xml.py").read_text()
	keep = re.search(r"^def keep_positions\(.*?(?=^def )", source, re.M | re.S)[0]
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(with_edits(keep, fix.ROW_EDITS), lib.__dict__)
	return lib


class TestProsallyKeepsAnEditTidy(FrappeTestCase):
	def test_two_added_steps_get_their_own_row_below(self):
		lib = library()

		drawn = lib._drawing(lib.keep_positions(OLD, NEW))["shapes"]

		self.assertEqual(drawn["a"], (100, 100, 100, 80))
		self.assertEqual(drawn["b"], (260, 100, 100, 80))
		self.assertGreater(drawn["c"][1], 180)
		self.assertEqual(drawn["c"][1], drawn["d"][1])

	def test_a_join_is_placed_after_the_steps_that_lead_into_it(self):
		new = diagram(
			["a", "b", "c", "d"],
			[*OLD_FLOWS, ("f2", "a", "c"), ("f3", "c", "d"), ("f4", "d", "0"), ("f5", "b", "0")],
			OLD_SHAPES + shape("c", 0, 0) + shape("d", 0, 0) + shape("0", 0, 0) + edge("f1", (0, 0)),
		).replace('<bpmn:sequenceFlow id="f1"', '<bpmn:exclusiveGateway id="0"/><bpmn:sequenceFlow id="f1"')

		drawn = library().keep_positions(OLD, new)

		shapes = library()._drawing(drawn)["shapes"]
		self.assertLess(shapes["c"][0], shapes["d"][0])
		self.assertLess(shapes["d"][0], shapes["0"][0])

	def test_more_crossing_lines_are_said_plainly_with_their_names(self):
		layout = import_script("ProsAlly: Lib Layout")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec((DATA / fix.WARNING).read_text(), layout.__dict__)
		audits = {
			OLD: {"crossings": 0, "crossingPairs": []},
			NEW: {"crossings": 1, "crossingPairs": [["B", "C"]]},
		}

		with patch.object(layout, "audit_layout", side_effect=audits.get):
			self.assertEqual(layout.crossing_warning(NEW, OLD), "")
			warning = layout.crossing_warning(OLD, NEW)

		self.assertIn('1 crossing line(s) where there were 0, around "B", "C"', warning)
