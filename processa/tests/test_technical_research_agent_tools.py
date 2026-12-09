# Copyright (c) 2026, one-fm and contributors
"""The Technical Research Agent's read tools, run the way the map engine runs a Server Script tool."""

from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import validate_script
from processa.patches.v1_0 import add_technical_research_agent_tools as tools_patch

DATA = Path(tools_patch.__file__).parent / "data"


def make_research(**values):
	work_item = frappe.get_doc(
		{"doctype": "Work Item", "title": "Source item", "work_item_type": "Task"}
	).insert()
	values.update(
		{"doctype": "Technical Research", "source_work_item": work_item.name, "assignee": "Administrator"}
	)
	return frappe.get_doc(values).insert()


def run_tool(tool, **arguments):
	result = {}
	code = (DATA / f"technical_research_{tool}.py").read_text()
	exec(code, {"frappe": frappe, "_": frappe._, "task_data": arguments, "result": result})
	return result


class TestTechnicalResearchAgentTools(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_every_script_passes_the_script_gate(self):
		for tool in tools_patch.TOOLS:
			code = (DATA / f"technical_research_{tool}.py").read_text()
			self.assertEqual(validate_script(code)["violations"], [], tool)

	def test_patch_installs_two_api_scripts_and_a_second_run_changes_nothing(self):
		tools_patch.execute()
		names = [f"Technical Research Agent - Tool {title}" for title in tools_patch.TOOLS.values()]
		before = frappe.get_all(
			"Server Script", filters={"name": ["in", names]}, fields=["name", "script_type", "modified"]
		)
		tools_patch.execute()
		after = frappe.get_all(
			"Server Script", filters={"name": ["in", names]}, fields=["name", "script_type", "modified"]
		)
		self.assertEqual(len(after), 2)
		self.assertEqual({row.script_type for row in after}, {"API"})
		self.assertEqual(before, after)

	def test_find_prior_research_needs_every_keyword(self):
		hit = make_research(title="Vector store", summary="A memory layer", new_approach="x")
		make_research(title="Vector store", summary="Only vectors")
		work_item = frappe.get_doc(
			{
				"doctype": "Work Item",
				"title": "Vector index",
				"work_item_type": "Task",
				"description": "<p>memory notes</p>",
			}
		).insert()
		result = run_tool("find_prior_research", keywords="vector memory")
		self.assertEqual([row["name"] for row in result["technical_research"]], [hit.name])
		self.assertIn(work_item.name, [row["name"] for row in result["work_items"]])
		self.assertEqual(
			set(result["technical_research"][0]),
			{"name", "title", "workflow_state", "report_link", "source_work_item", "summary", "new_approach"},
		)

	def test_find_prior_research_trims_text_and_refuses_no_keywords(self):
		make_research(title="Long", summary="z" * 900)
		row = run_tool("find_prior_research", keywords="long")["technical_research"][0]
		self.assertEqual(len(row["summary"]), 500)
		self.assertIn("error", run_tool("find_prior_research", keywords="  "))

	def test_list_platform_returns_each_kind_and_refuses_others(self):
		agents = run_tool("list_platform", kind="agents")["agents"]
		self.assertEqual(
			set(agents[0]),
			{"name", "description", "agent_type", "lifecycle_status", "enabled", "process_model"},
		)
		skills = run_tool("list_platform", kind="skills")["skills"]
		self.assertEqual(set(skills[0]), {"skill_name", "status", "tier", "description"})
		connectors = run_tool("list_platform", kind="connectors")["connectors"]
		self.assertIsInstance(connectors[0]["operations"], list)
		self.assertIn("agents, connectors, skills", run_tool("list_platform", kind="users")["error"])

	def test_the_tools_create_no_records(self):
		doctypes = ("Technical Research", "Work Item", "Server Script", "Error Log")
		before = [frappe.db.count(doctype) for doctype in doctypes]
		run_tool("find_prior_research", keywords="memory")
		run_tool("list_platform", kind="connectors")
		self.assertEqual([frappe.db.count(doctype) for doctype in doctypes], before)
