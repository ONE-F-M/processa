"""get_repo, get_tree and list_releases are plain HTTP rows."""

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

READ_OPERATIONS = ["get_repo", "get_tree", "list_releases"]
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

	def test_every_read_operation_is_a_plain_http_row(self):
		for op in REPO_READ_OPERATIONS:
			self.assertEqual(op["executionType"], "HTTP Request", op["value"])
		rows = frappe.get_all("BPMN Connector Operation", filters={"connector": "github", "operation_id": ["in", READ_OPERATIONS]}, fields=["handler_path"])
		self.assertFalse([r for r in rows if r.handler_path])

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
