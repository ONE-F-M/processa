from types import ModuleType

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_keeps_the_process_id_on_edit import EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

DIAGRAM = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL">'
	'<bpmn:collaboration id="c"><bpmn:participant id="p" processRef="{0}"/></bpmn:collaboration>'
	'<bpmn:process id="{0}">{1}</bpmn:process></bpmn:definitions>'
)


class TestProsAllyKeepsTheProcessId(FrappeTestCase):
	def test_an_edit_keeps_the_open_maps_process_id_and_its_note(self):
		module = ModuleType("lib_map_xml")
		module.frappe = frappe
		code = with_edits((DATA / "prosally_lib_map_xml.py").read_text(), EDITS)
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(code, module.__dict__)
		note = "<bpmn:documentation>Process note</bpmn:documentation>"

		merged, _removed = module.transfer_properties(
			DIAGRAM.format("leave_request_1a2b", note), DIAGRAM.format("Process_1", "")
		)

		self.assertNotIn("Process_1", merged)
		self.assertEqual(merged.count('"leave_request_1a2b"'), 2)
		self.assertIn("Process note", merged)
