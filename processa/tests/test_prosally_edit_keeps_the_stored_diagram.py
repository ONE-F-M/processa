# Copyright (c) 2026, one-fm and contributors
"""An edit merged into a stored map keeps the shapes and lines it did not change, without asking for it."""

from frappe.tests.utils import FrappeTestCase

from processa.tests.library import library
from processa.tests.test_prosally_operations import compiled, drawing_clashes, nine_task_map

apply_operations = library("prosally_lib_ir.py").apply_operations
map_xml = library("prosally_lib_map_xml.py")

ADD_A_STEP = [
	{"op": "add", "type": "userTask", "id": "t10", "name": "Extra Check", "lane": "hr"},
	{"op": "reconnect", "id": "f_t9_e", "to": "t10"},
	{"op": "add", "type": "sequenceFlow", "id": "f_t10_e", "from": "t10", "to": "e"},
]


class TestEditKeepsTheStoredDiagram(FrappeTestCase):
	def _edited(self):
		before = compiled(nine_task_map())
		edited, problem = apply_operations(map_xml.xml_to_ir(before), ADD_A_STEP)
		self.assertEqual(problem, "")
		return before, compiled(edited)

	def test_a_plain_merge_keeps_every_untouched_shape_and_line(self):
		before, fresh = self._edited()
		after, _removed = map_xml.transfer_properties(before, fresh)
		old, new = map_xml._drawing(before), map_xml._drawing(after)
		kept = set(old["nodes"])
		self.assertEqual({k: new["shapes"][k] for k in kept}, {k: old["shapes"][k] for k in kept})
		untouched = set(old["edges"]) - {"f_t9_e"}
		self.assertEqual({k: new["bodies"][k] for k in untouched}, {k: old["bodies"][k] for k in untouched})

	def test_only_the_new_and_changed_lines_are_routed_and_none_tangle(self):
		before, fresh = self._edited()
		after, _removed = map_xml.transfer_properties(before, fresh)
		old, new = map_xml._drawing(before), map_xml._drawing(after)
		self.assertNotEqual(old["bodies"]["f_t9_e"], new["bodies"].get("f_t9_e"))
		self.assertIn("f_t10_e", new["edges"])
		self.assertEqual(set(drawing_clashes(after)) - set(drawing_clashes(before)), set())

	def test_a_step_being_redrawn_keeps_the_fresh_layout(self):
		before, fresh = self._edited()
		after, _removed = map_xml.transfer_properties(before, fresh, skip_ids=("t10",))
		self.assertEqual(map_xml._drawing(after)["shapes"], map_xml._drawing(fresh)["shapes"])
