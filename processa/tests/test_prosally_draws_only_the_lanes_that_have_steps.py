# Copyright (c) 2026, one-fm and contributors
"""ProsAlly draws one lane per actor that has steps, adds System (Automatic) only for an automated step and drops an empty lane."""

import pathlib
from types import ModuleType
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_draws_only_the_lanes_that_have_steps as fix

DATA = pathlib.Path(fix.__file__).parent / "data"


def _ir_library():
	module = ModuleType("prosally_lib_ir")
	module.frappe = frappe
	exec(fix.patched_ir_library((DATA / "prosally_lib_ir.py").read_text()), module.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	return module


IR_LIB = _ir_library()


def _ir(*node_types, lanes=None):
	nodes = [{"id": f"n{i}", "type": kind, "name": f"Step {i}"} for i, kind in enumerate(node_types)]
	return {"nodes": nodes, "flows": [], **({"lanes": lanes} if lanes is not None else {})}


class TestDefaultLanes(FrappeTestCase):
	def test_a_human_only_process_gets_one_lane(self):
		ir = _ir("startEvent", "userTask", "endEvent")
		self.assertTrue(IR_LIB.ensure_default_lanes(ir))
		self.assertEqual(ir["lanes"], [{"id": "user", "name": "User"}])
		self.assertEqual({node["lane"] for node in ir["nodes"]}, {"user"})

	def test_an_automated_step_brings_the_system_lane(self):
		ir = _ir("startEvent", "userTask", "serviceTask", "endEvent")
		self.assertTrue(IR_LIB.ensure_default_lanes(ir))
		self.assertEqual([lane["id"] for lane in ir["lanes"]], ["user", "system"])
		self.assertEqual(ir["nodes"][2]["lane"], "system")
		self.assertEqual(ir["nodes"][1]["lane"], "user")

	def test_lanes_the_model_drew_are_left_alone(self):
		ir = _ir("userTask", lanes=[{"id": "hr", "name": "HR"}])
		self.assertFalse(IR_LIB.ensure_default_lanes(ir))
		self.assertEqual(ir["lanes"], [{"id": "hr", "name": "HR"}])

	def test_no_nodes_still_goes_back_to_the_model(self):
		self.assertFalse(IR_LIB.ensure_default_lanes({"nodes": []}))


class TestEmptyLanes(FrappeTestCase):
	def _two_lanes(self):
		ir = _ir(
			"userTask",
			"endEvent",
			lanes=[{"id": "user", "name": "User"}, {"id": "system", "name": "System (Automatic)"}],
		)
		for node in ir["nodes"]:
			node["lane"] = "user"
		return ir

	def test_a_lane_with_no_step_is_removed_and_named(self):
		ir = self._two_lanes()
		self.assertEqual(IR_LIB.drop_empty_lanes(ir), ["System (Automatic)"])
		self.assertEqual([lane["id"] for lane in ir["lanes"]], ["user"])

	def test_lanes_that_all_have_steps_stay(self):
		ir = self._two_lanes()
		ir["nodes"][1]["lane"] = "system"
		self.assertEqual(IR_LIB.drop_empty_lanes(ir), [])
		self.assertEqual(len(ir["lanes"]), 2)

	def test_the_last_lane_is_never_dropped(self):
		ir = _ir("userTask", lanes=[{"id": "user", "name": "User"}])
		self.assertEqual(IR_LIB.drop_empty_lanes(ir), [])
		self.assertEqual(len(ir["lanes"]), 1)


class TestSiteTextPatches(FrappeTestCase):
	def test_the_prompt_loses_the_two_lane_minimum_once(self):
		prompt = "intro\n" + "\n".join(old for old, _new in fix.PROMPT_EDITS) + "\ntail"
		patched = fix.patched_prompt(prompt)
		self.assertNotIn("at least 2 lanes", patched)
		self.assertNotIn("MINIMUM 2 LANES", patched)
		self.assertIn("never a lane without a step", patched)
		self.assertEqual(fix.patched_prompt(patched), patched)

	def test_a_prompt_missing_an_anchor_is_left_alone(self):
		self.assertEqual(fix.patched_prompt("no lane rules here"), "no lane rules here")

	def test_the_skill_stops_adding_a_second_lane_for_one_human(self):
		patched = fix.patched_skill(f"before {fix.SKILL_OLD} after")
		self.assertNotIn("at least two", patched)
		self.assertIn("One human and no automated step means one lane", patched)

	def test_the_generate_script_accepts_one_lane_and_drops_empty_ones(self):
		script = fix.LANE_CHECK_OLD + fix.LANE_COUNT_OLD + fix.LANE_PROBLEM_OLD
		patched = fix.patched_generate(script)
		self.assertIn("_ir_lib.drop_empty_lanes(ir_dict)", patched)
		self.assertIn("len(_lanes) < 1", patched)
		self.assertNotIn("< 2 lanes", patched)
		self.assertEqual(fix.patched_generate(patched), patched)
		self.assertEqual(fix.patched_generate("no anchors"), "no anchors")

	def test_the_ir_library_patch_runs_once(self):
		original = (DATA / "prosally_lib_ir.py").read_text()
		patched = fix.patched_ir_library(original)
		self.assertNotEqual(patched, original)
		self.assertEqual(fix.patched_ir_library(patched), patched)

	def test_the_prompt_is_looked_up_by_the_agents_id(self):
		def lookup(doctype, filters, *args, **kwargs):
			return "prosally" if filters == {"agent_id": "prosally_agent"} else None

		with (
			patch.object(frappe.db, "get_value", side_effect=lookup),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(fix, "_patch_prompt") as edit,
		):
			fix.execute()

		edit.assert_called_once_with("prosally")
