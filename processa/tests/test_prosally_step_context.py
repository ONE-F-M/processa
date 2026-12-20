# Copyright (c) 2026, one-fm and contributors
"""The server builds the same step context the editor does, from a saved map."""

import json
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_step_context_library as patch_module
from processa.tests.library import import_script

FIXTURES = Path(__file__).parent / "fixtures"
LIBRARY = "ProsAlly: Lib Step Context"
MODEL_TITLE = "Step Context Fixture"
PROCESS = "Visit Fixture"


def make_fixture_model():
	doc = frappe.get_doc(
		{
			"doctype": "BPMN Process Model",
			"title": MODEL_TITLE,
			"process_id": "step_context_fixture",
			"version": 1,
			"process_name": PROCESS,
			"bpmn_xml": (FIXTURES / "step_context_map.bpmn").read_text(),
		}
	)
	doc.flags.ignore_mandatory = True
	doc.flags.ignore_links = True
	doc.flags.ignore_validate = True
	return doc.insert(ignore_permissions=True)  # test fixture, no role under test


class TestBuildStepContext(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.expected = json.loads((FIXTURES / "step_context_expected.json").read_text())
		frappe.set_user("Administrator")
		cls.model = make_fixture_model().name

	def context(self, element_id):
		return import_script(LIBRARY).build_step_context(self.model, element_id)

	def test_a_script_task_has_the_editor_context_and_its_linked_script(self):
		context = self.context("Task_total")
		self.assertEqual(context["process_context"], self.expected["Task_total"])
		self.assertEqual(context["process_context"]["shape_kind"], "script_task")
		self.assertEqual(context["current_script"], "Fixture Total Script")
		self.assertEqual((context["element_id"], context["element_name"]), ("Task_total", "Add up"))
		self.assertEqual(context["element_type"], "ScriptTask")

	def test_a_task_in_an_agents_tools_box_is_an_agent_tool(self):
		context = self.context("Tool_lookup")
		self.assertEqual(context["process_context"], self.expected["Tool_lookup"])
		self.assertEqual(context["process_context"]["shape_kind"], "agent_tool")

	def test_a_task_in_a_libraries_box_is_marked_as_a_library_task(self):
		context = self.context("Lib_helpers")
		self.assertEqual(context["process_context"], self.expected["Lib_helpers"])
		self.assertTrue(context["process_context"]["is_library"])
		self.assertEqual(context["process_context"]["shape_kind"], "script_task")

	def test_a_user_task_carries_its_target_doctype(self):
		context = self.context("UserTask_visit")
		self.assertEqual(context["process_context"], self.expected["UserTask_visit"])
		self.assertEqual(context["doctype"], "Site Visit")
		self.assertNotIn("current_script", context)

	def test_a_user_task_without_a_form_has_no_doctype(self):
		context = self.context("UserTask_noform")
		self.assertEqual(context["process_context"], self.expected["UserTask_noform"])
		self.assertEqual(context["doctype"], "")

	def test_an_element_that_is_not_on_the_map_is_named_in_the_error(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			self.context("Task_missing")
		self.assertIn("Task_missing", str(caught.exception))

	def test_a_name_that_is_not_a_flow_element_is_refused(self):
		for not_an_element in ("Definitions_1", "Task_total_di"):
			with self.assertRaises(frappe.ValidationError):
				self.context(not_an_element)

	def test_a_process_model_that_does_not_exist_is_named_in_the_error(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			import_script(LIBRARY).build_step_context("No Such Model", "Task_total")
		self.assertIn("No Such Model", str(caught.exception))


class TestStepContextLibraryPatch(FrappeTestCase):
	def test_the_patch_creates_the_library_script_once_and_repairs_a_stale_one(self):
		frappe.db.delete("Server Script", {"name": patch_module.LIBRARY})
		patch_module.execute()
		patch_module.execute()
		self.assertEqual(frappe.db.count("Server Script", {"name": patch_module.LIBRARY}), 1)
		frappe.db.set_value("Server Script", patch_module.LIBRARY, "script", "# old")
		patch_module.execute()
		self.assertEqual(
			frappe.db.get_value("Server Script", patch_module.LIBRARY, "script"),
			patch_module.DATA_FILE.read_text(),
		)
