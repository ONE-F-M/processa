"""The perplexity_search search operation, run through dispatch_connector against a local stand-in for Perplexity with a fake key."""

import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_skills.tools.shape_tools import _connector_tool_result
from processa.patches.v1_0.seed_perplexity_search_connector import PERPLEXITY_SEARCH_CONNECTOR
from processa.processa_connectors.manifest import clear_manifest_cache
from processa.processa_connectors.seed import import_manifest
from processa.processa_engine.dispatch.connector import dispatch_connector

CONNECTOR = "perplexity_sim"
RESULTS = [{"title": "Frappe v15", "url": "https://frappe.io/v15", "snippet": "Release notes", "date": "2026-01-01"}]
SEEN = []


class _Perplexity(BaseHTTPRequestHandler):
	def do_POST(self):
		body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
		queries = body["query"]
		if self.headers.get("Authorization") != "Bearer fake-key":
			status, reply = 401, {"error": {"message": "Invalid API key", "type": "unauthorized"}}
		elif len(queries) > 5 or body["max_results"] > 20:
			status, reply = 400, {"error": {"message": "Validation error: at most 5 queries and max_results 20", "type": "invalid_request"}}
		else:
			status, reply = 200, {"results": RESULTS, "id": "x"}
		payload = json.dumps(reply).encode()
		self.send_response(status)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(payload)))
		self.end_headers()
		self.wfile.write(payload)

	def log_message(self, *args):
		pass


class TestPerplexitySearchSimulation(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.server = HTTPServer(("127.0.0.1", 0), _Perplexity)
		threading.Thread(target=cls.server.serve_forever, daemon=True).start()

	@classmethod
	def tearDownClass(cls):
		cls.server.shutdown()
		cls.server.server_close()
		super().tearDownClass()

	def setUp(self):
		SEEN.clear()
		manifest = copy.deepcopy(PERPLEXITY_SEARCH_CONNECTOR)
		manifest["connectorId"] = CONNECTOR
		manifest["execution"].update(baseUrl=f"http://127.0.0.1:{self.server.server_port}", allowInternalHosts=True)
		import_manifest(manifest, overwrite=True)
		self._set_key("fake-key")

	def _set_key(self, key):
		connector = frappe.get_doc("BPMN Connector", CONNECTOR)
		connector.auth_secret = key
		connector.save(ignore_permissions=True)  # test setup writes the throwaway connector
		clear_manifest_cache()

	def _search(self, **params):
		task = SimpleNamespace(data={})
		cfg = {"connectorId": CONNECTOR, "operation": "search", "resultVariable": "found", "connectorParams": json.dumps(params)}
		dispatch_connector(SimpleNamespace(context_doctype="", context_docname="", name="T", initiated_by="Administrator"), task, cfg, "search_web")
		return task, _connector_tool_result(task, cfg, {})

	def test_a_search_posts_to_search_with_the_key_and_returns_the_results(self):
		task, _ = self._search(query="Frappe framework v15 release notes")
		self.assertEqual((SEEN[0]["path"], SEEN[0]["auth"]), ("/search", "Bearer fake-key"))
		self.assertEqual(task.data["found"], {"results": RESULTS})

	def test_the_body_holds_query_as_a_list_max_results_as_a_number_and_the_filter_only_when_given(self):
		self._search(query="a\nb", max_results="7", search_domain_filter="frappe.io, github.com")
		self.assertEqual(SEEN[0]["body"], {"query": ["a", "b"], "max_results": 7, "search_domain_filter": ["frappe.io", "github.com"]})
		self._search(query="a")
		self.assertEqual(SEEN[1]["body"], {"query": ["a"], "max_results": 10})

	def test_six_queries_or_max_results_25_come_back_as_perplexitys_validation_error_and_the_run_continues(self):
		for params in ({"query": "1\n2\n3\n4\n5\n6"}, {"query": "a", "max_results": "25"}):
			task, tool_result = self._search(**params)
			self.assertEqual(tool_result["error"], "connector_failed")
			self.assertIn("HTTP 400", tool_result["message"])
			self.assertIn("Validation error", tool_result["message"])
			self.assertIsNone(task.data["found"])

	def test_a_wrong_or_missing_key_comes_back_as_perplexitys_status_and_message_and_the_run_continues(self):
		for key in ("wrong-key", ""):
			self._set_key(key)
			task, tool_result = self._search(query="a")
			self.assertEqual(tool_result["error"], "connector_failed")
			self.assertRegex(tool_result["message"], "401|no secret was found")
			self.assertIsNone(task.data["found"])
