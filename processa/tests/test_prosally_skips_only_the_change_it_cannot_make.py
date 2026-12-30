# Copyright (c) 2026, one-fm and contributors
"""An approved edit keeps every change that can be made and names the skipped one as the diagram does."""

import json
from functools import cache
from types import ModuleType
from unittest.mock import patch as mock_patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_skips_only_the_change_it_cannot_make as patch
from processa.processa_engine.agent_runtime.turn_state import clear_turn, get_turn, set_turn
from processa.tests.test_prosally_operations import nine_task_map

CONVERSATION = "_test_prosally_skips"
RENAME = {"op": "rename", "id": "t1", "name": "Raise Claim"}
IMPOSSIBLE = {"op": "set_condition", "id": "f_g_t5", "condition": "", "default": False}


def site_script(name: str) -> str:
	return frappe.db.get_value("Server Script", name, "script")


@cache
def site_library(name: str) -> ModuleType:
	"""The library as this site holds it; the data files lack what later patches edited in."""
	module = ModuleType(name)
	module.frappe = frappe
	exec(site_script(name), module.__dict__)  # nosemgrep
	return module


class TestProsallySkipsOnlyTheChangeItCannotMake(FrappeTestCase):
	def setUp(self):
		patch.execute()
		site_library.cache_clear()
		imports = mock_patch("builtins.import_script", site_library, create=True)
		imports.start()
		self.addCleanup(imports.stop)

	def apply(self, ir: dict, operations: list):
		return site_library("ProsAlly: Lib IR").apply_operations(ir, operations)

	def test_the_default_mark_comes_off_a_path_that_has_a_condition(self):
		ir = nine_task_map()
		next(f for f in ir["flows"] if f["id"] == "f_g_t5")["condition"] = "approved == False"
		edited, problem = self.apply(ir, [IMPOSSIBLE])
		self.assertEqual(problem, "")
		flow = next(f for f in edited["flows"] if f["id"] == "f_g_t5")
		self.assertEqual((flow.get("default"), flow["condition"]), (None, "approved == False"))

	def test_only_the_change_that_cannot_be_made_is_skipped(self):
		edited, problem = self.apply(nine_task_map(), [RENAME, IMPOSSIBLE])
		self.assertEqual(edited["nodes"][1]["name"], "Raise Claim")
		self.assertIn('the path "No" from "Approved?" to "Step 5"', problem)
		self.assertNotIn("f_g_t5", problem)
		self.assertNotIn("set_condition", problem)

	def test_no_skip_reason_shows_an_id_a_type_code_or_an_operation_name(self):
		plan = [
			{"op": "zz_op", "id": "t1"},
			"zz_text",
			{"op": "add", "id": "t1", "type": "userTask"},
			{"op": "add", "id": "zz_new", "type": "zz_kind"},
			{"op": "add", "id": "zz_flow", "type": "sequenceFlow", "from": "t1", "to": "zz_end"},
			{"op": "remove", "id": "zz_gone"},
			{"op": "rename", "id": "zz_gone", "name": "A"},
			{"op": "reconnect", "id": "zz_arrow", "to": "t1"},
			{"op": "reconnect", "id": "f_g_t5", "to": "zz_end"},
			{"op": "retype", "id": "zz_step", "type": "userTask"},
			{"op": "retype", "id": "t1", "type": "zz_kind"},
			{"op": "move", "id": "zz_step", "lane": "staff"},
			{"op": "move", "id": "t1", "lane": "zz_lane"},
			{"op": "set_condition", "id": "zz_arrow", "condition": "a == 1"},
			{"op": "remove_default", "id": "zz_arrow"},
			{"op": "set_documentation", "id": "zz_step", "text": "A"},
		]
		edited, problem = self.apply(nine_task_map(), plan)
		self.assertIsNone(edited)
		self.assertEqual(len(problem.splitlines()), len(plan))
		for inside in ("zz_", "f_g_t5", "with the id", "needs an id", "set_condition", "remove_default", "userTask"):
			self.assertNotIn(inside, problem)

	def reply(self, operations: list) -> dict:
		xml = site_library("ProsAlly: Lib Layout").compile_ir(nine_task_map())["xml"]
		request = "Rename Step 1 to Raise Claim and take the default mark off the No path"
		set_turn(
			CONVERSATION,
			{
				"user_text": "Yes, proceed",
				"process_name": "Nine",
				"current_xml": xml,
				"chat_history": [{"role": "user", "content": request}],
			},
		)
		self.addCleanup(clear_turn, CONVERSATION)
		model = json.dumps({"operations": operations})
		with mock_patch.object(site_library("ProsAlly: Lib Context"), "complete_sub_prompt", return_value=model):
			exec(  # nosemgrep
				site_script("ProsAlly – Tool Modify Process v2"),
				{"frappe": frappe, "context_docname": CONVERSATION, "result": {}, "bpmn_id": "x"},
			)
		return get_turn(CONVERSATION)["output"]

	def test_the_reply_saves_the_rest_and_lists_what_was_skipped(self):
		output = self.reply([RENAME, IMPOSSIBLE])
		self.assertIn("Raise Claim", output["bpmn_xml"])
		changed, not_done = output["response"].split("Not done:")
		self.assertNotIn("default mark", changed)
		self.assertIn('I skipped the change to the path "No"', not_done)

	def test_when_nothing_can_be_made_the_reply_asks_for_no_arrow_name(self):
		response = self.reply([IMPOSSIBLE])["response"]
		self.assertIn("needs a condition", response)
		self.assertNotIn("Name the step or arrow", response)
		self.assertNotIn("set_condition", response)


class TestPatchOnASiteWithoutTheScripts(FrappeTestCase):
	def test_the_patch_leaves_a_site_without_the_prosally_scripts_alone(self):
		names = [script for script, _edits, _marker in patch.EDITS]
		for name in names:
			frappe.delete_doc("Server Script", name, force=True, ignore_permissions=True, ignore_missing=True)  # test fixture

		patch.execute()

		self.assertEqual([name for name in names if frappe.db.exists("Server Script", name)], [])
