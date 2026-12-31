# Copyright (c) 2026, one-fm and contributors
"""An annotated map is edited in place, and a held change names each element once."""

import copy

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_edits_beside_boundary_events as in_place
from processa.patches.v1_0 import prosally_names_what_holds_a_change as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script

MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="p">'
	'<bpmn:userTask id="review" name="Review"/>'
	'<bpmn:textAnnotation id="note"><bpmn:text>Cap</bpmn:text></bpmn:textAnnotation>'
	'<bpmn:association id="link" sourceRef="review" targetRef="note"/>'
	"</bpmn:process></bpmn:definitions>"
)
NO_CONSTRAINTS = {"ruled_out": [], "only_what_is_named": True}


class TestProsallyNamesWhatHoldsAChange(FrappeTestCase):
	def test_an_annotated_map_can_be_read_for_an_edit_in_place(self):
		lib = import_script("ProsAlly: Lib Map XML")
		source = with_edits((DATA / in_place.FUNCTIONS).read_text(), fix.MAP_EDITS)
		exec(source, lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

		ir = lib.ir_beside_fixed_elements(MAP)

		self.assertEqual([n["id"] for n in ir["nodes"]], ["review"])

	def test_an_event_gateway_keeps_its_kind_when_a_step_is_added(self):
		lib = import_script("ProsAlly: Lib Map XML")
		source = with_edits((DATA / in_place.FUNCTIONS).read_text(), fix.MAP_EDITS)
		exec(source, lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		gateway = (
			'<bpmn:eventBasedGateway id="wait"/><bpmn:endEvent id="done"/>'
			'<bpmn:sequenceFlow id="f1" sourceRef="review" targetRef="wait"/>'
			'<bpmn:sequenceFlow id="f2" sourceRef="wait" targetRef="done"/></bpmn:process>'
		)
		shapes = "".join(
			f'<bpmndi:BPMNShape id="{i}_di" bpmnElement="{i}"><dc:Bounds x="{x}" y="0" width="50" height="50"/>'
			"</bpmndi:BPMNShape>"
			for i, x in (("review", 0), ("wait", 100), ("done", 200))
		)
		xml = MAP.replace("</bpmn:process>", gateway).replace(
			"</bpmn:definitions>",
			'<bpmndi:BPMNDiagram xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
			'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" id="d"><bpmndi:BPMNPlane id="pl">'
			f"{shapes}</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>",
		)
		before = lib.ir_beside_fixed_elements(xml)
		after = copy.deepcopy(before)
		after["nodes"].append({"id": "tell", "type": "userTask", "name": "Tell"})
		next(f for f in after["flows"] if f["id"] == "f2")["to"] = "tell"
		after["flows"].append({"id": "f3", "from": "tell", "to": "done"})

		written, problem = lib.write_edit(xml, before, after)

		self.assertEqual(problem, "")
		self.assertIn("eventBasedGateway", written)

	def test_an_unnamed_element_is_named_by_type_and_id(self):
		lib = import_script("ProsAlly: Lib Replies")
		source = with_edits((DATA / "prosally_lib_replies.py").read_text(), fix.REPLY_EDITS)
		exec(source, lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		after = MAP.replace('id="note"', 'id="other"')

		lines = lib.unrequested_changes(MAP, after, "rename it", NO_CONSTRAINTS)

		self.assertEqual(len(lines), 1)
		self.assertIn('the text annotation "note"', lines[0].replace("\u201c", '"').replace("\u201d", '"'))
