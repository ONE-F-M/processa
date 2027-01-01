# Copyright (c) 2026, one-fm and contributors
"""ProsAlly adds a timer on a step."""

import copy
from xml.etree import ElementTree as ET

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_adds_a_boundary_timer as fix
from processa.patches.v1_0 import prosally_edits_beside_boundary_events as in_place
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script
from processa.tests.test_prosally_edits_beside_boundary_events import MAP

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
TIMER = {
	"id": "due",
	"type": "boundaryEvent",
	"name": "7 days",
	"on": "pay",
	"duration": "P7D",
	"interrupting": True,
}


class TestProsallyAddsABoundaryTimer(FrappeTestCase):
	def setUp(self):
		self.lib = import_script("ProsAlly: Lib Map XML")
		# The writer is rebuilt from its file, so the test does not depend on what the site has applied.
		source = "def write_edit(" + (DATA / in_place.FUNCTIONS).read_text().split("def write_edit(", 1)[1]
		writer = with_edits(source, fix.map_edits())
		exec(
			(DATA / in_place.FUNCTIONS).read_text(), self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(
			writer, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		self.before = self.lib.ir_beside_fixed_elements(MAP)

	def test_a_timer_is_attached_with_its_duration_and_path(self):
		after = copy.deepcopy(self.before)
		after["nodes"] += [dict(TIMER), {"id": "stop", "type": "endEvent", "name": "Stopped"}]
		after["flows"].append({"id": "f3", "from": "due", "to": "stop"})

		xml, problem = self.lib.write_edit(MAP, self.before, after)

		self.assertEqual(problem, "")
		new = {e.get("id"): e for e in ET.fromstring(xml).iter() if e.get("id")}
		self.assertEqual(new["due"].get("attachedToRef"), "pay")
		self.assertEqual(next(new["due"].iter(BPMN + "timeDuration")).text, '"P7D"')
		self.assertEqual(new["f3"].get("sourceRef"), "due")
		self.assertIn("due_di", new)
		self.assertIn("stop_di", new)

	def test_a_timer_the_step_already_has_is_refused(self):
		existing = MAP.replace(
			'<bpmn:timerEventDefinition id="t"/>',
			'<bpmn:timerEventDefinition id="t"><bpmn:timeDuration>"P7D"</bpmn:timeDuration></bpmn:timerEventDefinition>',
		)
		after = copy.deepcopy(self.before)
		after["nodes"] += [{**TIMER, "on": "review"}]

		xml, problem = self.lib.write_edit(existing, self.before, after)

		self.assertIsNone(xml)
		self.assertIn("already has that timer", problem)

	def test_only_a_task_takes_a_timer_and_it_needs_a_duration(self):
		ir_lib = import_script("ProsAlly: Lib IR")
		exec(
			fix.IR_HANDLER, ir_lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		nodes = [{"id": "pay", "type": "userTask"}, {"id": "gate", "type": "exclusiveGateway"}]
		ir = {"nodes": nodes, "flows": [], "lanes": []}

		self.assertIn(
			"attached to a step", ir_lib._add_timer(ir, {"id": "t", "on": "gate", "duration": "P1D"})
		)
		self.assertIn(
			"needs a duration", ir_lib._add_timer(ir, {"id": "t", "on": "pay", "duration": "30 days"})
		)
		self.assertEqual(ir_lib._add_timer(ir, {"id": "t", "on": "pay", "duration": "P30D"}), "")
