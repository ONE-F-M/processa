# Copyright (c) 2026, one-fm and contributors
from unittest.mock import patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.technical_research_uses_http_operations import execute
from processa.processa_connectors.manifest import clear_manifest_cache, get_execution_spec
from processa.processa_connectors.operations import http
from processa.processa_connectors.seed import import_operation

REQUESTS = "requests.request"


class FakeResponse:
	def __init__(self, body, content_type):
		self.content = body.encode()
		self.headers = {"Content-Type": content_type}
		self.encoding = "utf-8"
		self.text = body
		self.status_code = 200

	def raise_for_status(self):
		return None


def run(connector, operation, params, response):
	clear_manifest_cache()
	spec = get_execution_spec(connector, operation)
	with patch.object(http, "_apply_auth"), patch(REQUESTS, return_value=response) as call:
		result = http.execute(spec, params, {})
	return result, call


class TestTechnicalResearchHttpOperations(FrappeTestCase):
	def setUp(self):
		execute()

	def tearDown(self):
		frappe.db.rollback()
		clear_manifest_cache()

	def test_second_run_changes_nothing_and_the_old_connector_is_gone(self):
		count = frappe.db.count("BPMN Connector Operation", {"connector": "github"})
		execute()
		self.assertEqual(frappe.db.count("BPMN Connector Operation", {"connector": "github"}), count)
		self.assertFalse(frappe.db.exists("BPMN Connector", "technical_research"))
		self.assertFalse(frappe.db.exists("BPMN Connector Operation", {"connector": "technical_research"}))

	def test_the_old_handler_operations_are_removed(self):
		for operation in ("get_readme", "get_file"):
			import_operation("github", {"value": operation, "executionType": "Python Handler"}, 99)
		execute()
		for operation in ("get_readme", "get_file"):
			self.assertFalse(
				frappe.db.exists(
					"BPMN Connector Operation", {"connector": "github", "operation_id": operation}
				)
			)

	def test_get_file_text_asks_for_the_raw_file_and_returns_its_text(self):
		params = {"owner": "ONE-F-M", "repo": "processa", "path": "/processa/a b.py/", "ref": "main"}
		result, call = run("github", "get_file_text", params, FakeResponse("print(1)", "text/plain"))
		method, url = call.call_args.args
		self.assertEqual(method, "GET")
		self.assertIn("repos/ONE-F-M/processa/contents/processa/a%20b.py", url)
		self.assertTrue(url.endswith("?ref=main"))
		self.assertEqual(call.call_args.kwargs["headers"]["Accept"], "application/vnd.github.raw+json")
		self.assertEqual(result, {"text": "print(1)"})

	def test_get_readme_text_returns_the_readme(self):
		result, call = run(
			"github",
			"get_readme_text",
			{"owner": "ONE-F-M", "repo": "processa"},
			FakeResponse("# Title", "text/plain"),
		)
		self.assertTrue(call.call_args.args[1].endswith("repos/ONE-F-M/processa/readme"))
		self.assertEqual(result, {"text": "# Title"})

	def test_search_code_limits_the_search_to_the_repository(self):
		body = '{"total_count": 1, "items": [{"path": "a.py", "text_matches": [{"fragment": "x"}]}]}'
		result, call = run(
			"github",
			"search_code",
			{"owner": "ONE-F-M", "repo": "one_fm", "text": "shift"},
			FakeResponse(body, "application/json"),
		)
		self.assertIn("q=shift+repo%3AONE-F-M%2Fone_fm", call.call_args.args[1])
		self.assertEqual((result["total"], result["items"][0]["path"]), (1, "a.py"))

	def test_fetch_page_sends_the_url_to_the_web_fetch_tool(self):
		result, call = run(
			"claude_web_search",
			"fetch_page",
			{"url": 'https://example.com/a"b'},
			FakeResponse('{"content": [{"type": "text", "text": "Hello"}]}', "application/json"),
		)
		sent = call.call_args.kwargs["json"]
		self.assertEqual(sent["tools"][0]["type"], "web_fetch_20250910")
		self.assertIn('https://example.com/a"b', sent["messages"][0]["content"])
		self.assertEqual(call.call_args.kwargs["headers"]["anthropic-beta"], "web-fetch-2025-09-10")
		self.assertEqual(result["content"][0]["text"], "Hello")

	def test_a_failing_call_raises_instead_of_returning_empty(self):
		class Refused(FakeResponse):
			status_code = 403

			def raise_for_status(self):
				raise requests.HTTPError("403", response=self)

		with self.assertRaises(http.ConnectorHTTPError):
			run(
				"github",
				"get_file_text",
				{"owner": "o", "repo": "r", "path": "p"},
				Refused("no", "text/plain"),
			)
