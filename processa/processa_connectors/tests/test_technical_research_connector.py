# Copyright (c) 2026, one-fm and contributors
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.seed_technical_research_connector import TECHNICAL_RESEARCH_CONNECTOR, execute
from processa.processa_connectors.operations import technical_research as ops

MODULE = "processa.processa_connectors.operations.technical_research"
THIS_FILE = "processa/processa/processa_connectors/operations/technical_research.py"


class TestTechnicalResearchConnector(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_seed_creates_the_connector_and_a_second_run_changes_nothing(self):
		execute()
		modified = frappe.db.get_value("BPMN Connector", "technical_research", "modified")
		execute()
		self.assertEqual(frappe.db.get_value("BPMN Connector", "technical_research", "modified"), modified)
		for operation in TECHNICAL_RESEARCH_CONNECTOR["operations"]:
			self.assertTrue(callable(frappe.get_attr(operation["handlerPath"])))

	def test_read_page_strips_markup_and_trims(self):
		page = {
			"ok": True,
			"url": "https://example.com/final",
			"status": 200,
			"content_type": "text/html",
			"body": "<html><style>p{}</style><script>bad()</script><p>Hello &amp; welcome</p><p>"
			+ "w" * 13000
			+ "</p></html>",
		}
		with patch(f"{MODULE}.fetch_url", return_value=page):
			result = ops.read_page({"url": "https://example.com"}, {})
		self.assertEqual(
			(result["url"], result["status"], result["trimmed"]), ("https://example.com/final", 200, True)
		)
		self.assertEqual(len(result["text"]), 12000)
		self.assertTrue(result["text"].startswith("Hello & welcome w"))
		self.assertNotIn("bad()", result["text"])

	def test_read_page_refuses_internal_hosts_without_fetching(self):
		for url in ("http://localhost", "http://10.0.0.5"):
			with patch("requests.get") as get:
				result = ops.read_page({"url": url}, {})
			self.assertIn("internal address", result["error"])
			get.assert_not_called()

	def test_search_code_matches_ignoring_case_and_names_the_limit(self):
		files = ["processa/processa/a.py", "processa/processa/b.py"]
		contents = {
			path: {"ok": True, "path": path, "content": "x\nHas Memory_Search here\n" * 40} for path in files
		}
		with (
			patch(f"{MODULE}.list_files", return_value=files),
			patch(f"{MODULE}.read_text", side_effect=lambda path: contents[path]),
		):
			result = ops.search_code({"text": "memory_search", "apps": "processa"}, {})
		self.assertEqual(len(result["matches"]), 50)
		self.assertEqual(result["stopped_by"], "matches")
		self.assertEqual(
			result["matches"][0], {"path": files[0], "line": 2, "text": "Has Memory_Search here"}
		)

	def test_search_code_stops_at_the_time_limit(self):
		with (
			patch(f"{MODULE}.list_files", return_value=["processa/a.py"]),
			patch("time.monotonic", side_effect=[0, 31]),
		):
			result = ops.search_code({"text": "x", "apps": "processa"}, {})
		self.assertEqual((result["matches"], result["stopped_by"]), ([], "time"))

	def test_search_code_finds_a_real_file_and_refuses_other_apps(self):
		result = ops.search_code({"text": "def search_code(", "apps": "processa, frappe_agile"}, {})
		self.assertIn(THIS_FILE, [match["path"] for match in result["matches"]])
		for apps in ("frappe", "processa,erpnext", ""):
			self.assertIn(
				"processa, one_fm, frappe_agile", ops.search_code({"text": "x", "apps": apps}, {})["error"]
			)

	def test_read_code_file_trims_and_refuses_paths_outside_apps(self):
		self.assertIn("def read_page(", ops.read_code_file({"path": THIS_FILE}, {})["content"])
		with patch(
			f"{MODULE}.read_text",
			return_value={"ok": True, "path": "p", "content": "y" * 25000, "truncated": False},
		):
			result = ops.read_code_file({"path": "p.py"}, {})
		self.assertEqual((len(result["content"]), result["trimmed"]), (20000, True))
		for path in ("../../sites/common_site_config.json", "processa/processa/hooks.pyc"):
			self.assertIn("Refusing", ops.read_code_file({"path": path}, {})["error"])
