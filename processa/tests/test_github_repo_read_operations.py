"""get_repo, get_tree and list_releases are plain HTTP rows; get_readme and get_file are handlers that decode GitHub's base64 content."""

import base64
import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_skills.tools.shape_tools import _connector_tool_result
from processa.patches.v1_0 import add_github_repo_read_operations
from processa.patches.v1_0.seed_github_connector import GITHUB_CONNECTOR, REPO_READ_OPERATIONS
from processa.processa_connectors.manifest import clear_manifest_cache
from processa.processa_connectors.operations import github as gh
from processa.processa_connectors.operations import http as http_ops
from processa.processa_connectors.seed import import_manifest
from processa.processa_engine.dispatch.connector import dispatch_connector

READ_OPERATIONS = ["get_repo", "get_readme", "get_tree", "get_file", "list_releases"]
HANDLERS = ["get_readme", "get_file"]
PARAMS = {"owner": "frappe", "repo": "frappe"}
API = "https://api.github.com/repos/frappe/frappe"


def _response(body, status=200):
	response = requests.Response()
	response.status_code = status
	response.url = API
	response.reason = "Not Found" if status == 404 else "OK"
	response.headers["Content-Type"] = "application/json; charset=utf-8"
	text = body if isinstance(body, (str, bytes)) else json.dumps(body)
	response._content = text if isinstance(text, bytes) else text.encode()
	return response


def _b64(text):
	return base64.b64encode(text.encode()).decode()


class TestRepoReadOperations(FrappeTestCase):
	def setUp(self):
		import_manifest(GITHUB_CONNECTOR, overwrite=False)
		frappe.db.delete("BPMN Connector Operation", {"connector": "github", "operation_id": ["in", READ_OPERATIONS]})
		add_github_repo_read_operations.execute()
		clear_manifest_cache()

	def _run(self, operation, response, **params):
		task = SimpleNamespace(data={})
		cfg = {"connectorId": "github", "operation": operation, "resultVariable": "out", "connectorParams": json.dumps({**PARAMS, **params})}
		instance = SimpleNamespace(context_doctype="", context_docname="", name="T", initiated_by="Administrator")
		with (
			patch.object(http_ops, "_github_app_token", return_value="t"),
			patch.object(gh, "_token", return_value="t"),
			patch("requests.request", return_value=response) as request,
		):
			dispatch_connector(instance, task, cfg, "github_read")
		return task, _connector_tool_result(task, cfg, {}), request

	def test_only_get_readme_and_get_file_are_handlers(self):
		for op in REPO_READ_OPERATIONS:
			is_handler = op["value"] in HANDLERS
			self.assertEqual(op["executionType"], "Python Handler" if is_handler else "HTTP Request", op["value"])
			if is_handler:
				self.assertTrue(callable(getattr(gh, op["handlerPath"].rsplit(".", 1)[1])), op["value"])
		rows = frappe.get_all("BPMN Connector Operation", filters={"connector": "github", "operation_id": ["in", READ_OPERATIONS]}, fields=["operation_id", "handler_path"])
		self.assertEqual({r.operation_id for r in rows if r.handler_path}, set(HANDLERS))

	def test_get_repo_maps_the_repository_fields(self):
		body = {"full_name": "frappe/frappe", "description": "d", "default_branch": "develop", "license": {"name": "MIT License"}, "stargazers_count": 9, "open_issues_count": 3, "pushed_at": "2026-01-01T00:00:00Z", "archived": False, "id": 1}
		task, _, request = self._run("get_repo", _response(body))
		self.assertEqual(task.data["out"], {"full_name": "frappe/frappe", "description": "d", "default_branch": "develop", "license": "MIT License", "stars": 9, "open_issues": 3, "pushed_at": "2026-01-01T00:00:00Z", "archived": False})
		self.assertEqual(request.call_args.args[1], API)

	def test_get_tree_defaults_to_head_with_recursive_and_returns_the_truncated_flag(self):
		body = {"sha": "s", "tree": [{"path": "a.py", "type": "blob"}], "truncated": True}
		task, _, request = self._run("get_tree", _response(body))
		self.assertEqual(request.call_args.args[1], f"{API}/git/trees/HEAD?recursive=1")
		self.assertEqual(task.data["out"], {"tree": body["tree"], "truncated": True})
		_, _, request = self._run("get_tree", _response(body), ref="v15")
		self.assertEqual(request.call_args.args[1], f"{API}/git/trees/v15?recursive=1")

	def test_list_releases_asks_for_ten_and_returns_the_list(self):
		releases = [{"tag_name": "v15.1.0", "name": "15.1", "published_at": "2026-01-02T00:00:00Z", "html_url": "https://x/r"}]
		task, _, request = self._run("list_releases", _response(releases))
		self.assertEqual(request.call_args.args[1], f"{API}/releases?per_page=10")
		self.assertEqual(task.data["out"], {"releases": releases})

	def test_get_readme_returns_the_path_and_the_decoded_text(self):
		task, _, request = self._run("get_readme", _response({"path": "README.md", "encoding": "base64", "content": _b64("Hello é")}))
		self.assertEqual(request.call_args.args[1], f"{API}/readme")
		self.assertEqual(task.data["out"], {"path": "README.md", "text": "Hello é"})

	def test_get_file_returns_text_size_and_link_and_sends_the_encoded_path_and_ref(self):
		body = {"path": "a b/a.py", "encoding": "base64", "content": _b64("x = 1"), "size": 5, "html_url": "https://github.com/frappe/frappe/blob/v15/a.py"}
		task, _, request = self._run("get_file", _response(body), path="a b/a.py", ref="v15")
		self.assertEqual(request.call_args.args[1], f"{API}/contents/a%20b/a.py?ref=v15")
		self.assertEqual(task.data["out"], {"text": "x = 1", "size": 5, "html_url": body["html_url"]})

	def test_get_file_on_a_directory_returns_the_entry_names(self):
		task, _, request = self._run("get_file", _response([{"name": "a.py", "type": "file"}, {"name": "sub", "type": "dir"}]), path="pkg")
		self.assertEqual(request.call_args.args[1], f"{API}/contents/pkg")
		self.assertEqual(task.data["out"], {"entries": ["a.py", "sub"]})

	def test_get_file_over_the_contents_api_size_says_the_file_is_too_large(self):
		task, result, _ = self._run("get_file", _response({"path": "big.bin", "encoding": "none", "content": ""}), path="big.bin")
		self.assertEqual(result["error"], "connector_failed")
		self.assertIn("too large", result["message"])

	def test_owner_and_repo_must_be_plain_names(self):
		task, result, request = self._run("get_readme", _response({}), owner="frappe/../x")
		self.assertEqual(result["error"], "connector_failed")
		self.assertIn("plain GitHub names", result["message"])
		request.assert_not_called()

	def test_a_missing_or_unreadable_repository_reaches_the_tool_result_with_githubs_status_and_message(self):
		for operation in ("get_repo", "get_tree", "list_releases", "get_readme", "get_file"):
			task, result, _ = self._run(operation, _response('{"message": "Not Found"}', status=404), path="a.py")
			self.assertEqual(result["error"], "connector_failed", operation)
			self.assertRegex(result["message"], "404.*Not Found")
			self.assertIsNone(task.data["out"])

	def test_a_response_above_the_connector_limit_says_so_in_the_tool_result(self):
		task, result, _ = self._run("get_tree", _response(b"x" * (http_ops._MAX_RESPONSE_BYTES + 1)))
		self.assertEqual(result["error"], "connector_failed")
		self.assertIn("above the", result["message"])
		self.assertIsNone(task.data["out"])
