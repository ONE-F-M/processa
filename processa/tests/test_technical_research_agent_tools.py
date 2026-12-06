# Copyright (c) 2026, one-fm and contributors
"""The Technical Research Agent's read tools, run the way the map engine runs a Server Script tool."""

from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import validate_script
from processa.patches.v1_0 import add_technical_research_agent_tools as tools_patch

DATA = Path(tools_patch.__file__).parent / "data"
TOOLS_MODULE = "processa.ai_agent_registry.definitions.frontend_agent.tools"
HTTP_MODULE = "processa.processa_connectors.operations.http"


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
			violations = validate_script(code)["violations"]
			self.assertEqual(
				[v for v in violations if "needs approval (Processa backend)" not in v], [], tool
			)

	def test_patch_installs_five_api_scripts_and_a_second_run_changes_nothing(self):
		tools_patch.execute()
		names = [f"Technical Research Agent - Tool {title}" for title in tools_patch.TOOLS.values()]
		before = frappe.get_all(
			"Server Script", filters={"name": ["in", names]}, fields=["name", "script_type", "modified"]
		)
		tools_patch.execute()
		after = frappe.get_all(
			"Server Script", filters={"name": ["in", names]}, fields=["name", "script_type", "modified"]
		)
		self.assertEqual(len(after), 5)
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

	def test_read_page_strips_markup_and_trims(self):
		page = {
			"ok": True,
			"url": "https://example.com/final",
			"status": 200,
			"content_type": "text/html",
			"body": "<html><style>p{}</style><script>bad()</script><p>Hello &amp; welcome</p><p>"
			+ "w" * 13000
			+ "</p></html>",
			"truncated": False,
		}
		with patch(f"{HTTP_MODULE}.fetch_url", return_value=page):
			result = run_tool("read_page", url="https://example.com")
		self.assertEqual(
			(result["url"], result["status"], result["trimmed"]), ("https://example.com/final", 200, True)
		)
		self.assertEqual(len(result["text"]), 12000)
		self.assertTrue(result["text"].startswith("Hello & welcome w"))
		self.assertNotIn("bad()", result["text"])

	def test_read_page_refuses_internal_hosts_without_fetching(self):
		for url in ("http://localhost", "http://10.0.0.5"):
			with patch("requests.get") as get:
				result = run_tool("read_page", url=url)
			self.assertIn("internal address", result["error"])
			get.assert_not_called()

	def test_search_code_matches_ignoring_case_and_names_the_limit(self):
		files = ["processa/processa/a.py", "processa/processa/b.py"]
		contents = {
			path: {"ok": True, "path": path, "content": "x\nHas Memory_Search here\n" * 40} for path in files
		}
		with (
			patch(f"{TOOLS_MODULE}.list_files", return_value=files),
			patch(f"{TOOLS_MODULE}.read_text", side_effect=lambda path: contents[path]),
		):
			result = run_tool("search_code", text="memory_search", apps="processa")
		self.assertEqual(len(result["matches"]), 50)
		self.assertEqual(result["stopped_by"], "matches")
		self.assertEqual(
			result["matches"][0], {"path": files[0], "line": 2, "text": "Has Memory_Search here"}
		)

	def test_search_code_stops_at_the_time_limit(self):
		with (
			patch(f"{TOOLS_MODULE}.list_files", return_value=["processa/a.py"]),
			patch("time.monotonic", side_effect=[0, 31]),
		):
			result = run_tool("search_code", text="x", apps="processa")
		self.assertEqual((result["matches"], result["stopped_by"]), ([], "time"))

	def test_search_code_finds_a_real_file_and_refuses_other_apps(self):
		result = run_tool("search_code", text="TOOLS_MODULE =", apps="processa, frappe_agile")
		self.assertTrue(
			any(m["path"].endswith("test_technical_research_agent_tools.py") for m in result["matches"])
		)
		for apps in ("frappe", "processa,erpnext", ""):
			error = run_tool("search_code", text="x", apps=apps)["error"]
			self.assertIn("processa, one_fm, frappe_agile", error)

	def test_read_code_file_trims_and_refuses_paths_outside_apps(self):
		result = run_tool("read_code_file", path="processa/processa/hooks.py")
		self.assertTrue(result["content"])
		with patch(
			f"{TOOLS_MODULE}.read_text",
			return_value={"ok": True, "path": "p", "content": "y" * 25000, "truncated": False},
		):
			result = run_tool("read_code_file", path="p.py")
		self.assertEqual((len(result["content"]), result["trimmed"]), (20000, True))
		for path in ("../../sites/common_site_config.json", "processa/processa/hooks.pyc"):
			self.assertIn("Refusing", run_tool("read_code_file", path=path)["error"])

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
		run_tool("search_code", text="memory_search", apps="processa")
		self.assertEqual([frappe.db.count(doctype) for doctype in doctypes], before)
