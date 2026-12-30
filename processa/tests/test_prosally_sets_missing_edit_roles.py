# Copyright (c) 2026, one-fm and contributors
"""A status step with no editable role gets its lane's role, set by the script and not the model."""

from xml.etree import ElementTree as ET

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import inspect_script
from processa.patches.v1_0 import prosally_sets_missing_edit_roles as patch
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

SPIFF = "http://spiffworkflow.org/bpmn/schema/1.0/core"
NAMESPACES = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "spiffworkflow": SPIFF}

XML = f"""<bpmn:definitions xmlns:bpmn="{NAMESPACES["bpmn"]}" xmlns:spiffworkflow="{SPIFF}">
<bpmn:process id="p"><bpmn:laneSet id="ls">
<bpmn:lane id="l1" name="System Manager"><bpmn:flowNodeRef>blank</bpmn:flowNodeRef><bpmn:flowNodeRef>set</bpmn:flowNodeRef></bpmn:lane>
<bpmn:lane id="l2" name="No Such Role"><bpmn:flowNodeRef>nobody</bpmn:flowNodeRef></bpmn:lane>
</bpmn:laneSet>
<bpmn:serviceTask id="blank" name="Set Completed" spiffworkflow:onlyAllowEdit="" />
<bpmn:serviceTask id="set" name="Set Open" spiffworkflow:onlyAllowEdit="Guest"><bpmn:incoming>f</bpmn:incoming></bpmn:serviceTask>
<bpmn:serviceTask id="nobody" name="Set Rejected"></bpmn:serviceTask>
</bpmn:process></bpmn:definitions>"""


def set_lane_roles(ids: list) -> tuple:
	namespace = {"frappe": frappe, "register_namespaces": lambda: None, "_ns": lambda: NAMESPACES}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(patch.SET_ROLES, namespace)
	return namespace["set_lane_roles"](XML, ids)


class TestLaneEditRoles(FrappeTestCase):
	def test_a_step_gets_its_lanes_role_and_a_lane_that_is_no_role_is_left(self):
		xml, done, left = set_lane_roles(["blank", "set", "nobody", "removed"])
		roles = {e.get("id"): e.get("{%s}onlyAllowEdit" % SPIFF) for e in ET.fromstring(xml).iter()}
		self.assertEqual((roles["blank"], roles["set"], roles["nobody"]), ("System Manager", "Guest", None))
		self.assertEqual(done, [("Set Completed", "System Manager")])
		self.assertEqual(left, ["Set Rejected"])

	def test_the_new_code_imports_nothing_the_map_libraries_do_not_already_use(self):
		found = {f["name"] for block in (patch.SET_ROLES, patch.ROLE_REPLIES) for f in inspect_script(block)}
		self.assertLessEqual(found, {"xml.etree.ElementTree"})

	def test_only_role_items_are_dropped_from_what_was_not_done(self):
		namespace = {"frappe": frappe}
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(patch.ROLE_REPLIES, namespace)
		items = ["Setting an editable role for 'Set Completed' cannot be made", "Add a user task"]
		self.assertEqual(namespace["without_role_items"](items), ["Add a user task"])

	def test_each_edit_finds_its_anchor_once(self):
		for anchor, new in patch.MODIFY_EDITS:
			self.assertIn(new, with_edits(anchor, ((anchor, new),)))
