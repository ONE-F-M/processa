"""The Perplexity connector, the github repository reads and the Technical Research Agent role seed once, and fetch_url checks every redirect."""

import ipaddress
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import (
	add_github_repo_read_operations,
	add_technical_research_agent_role,
	seed_github_connector,
	seed_perplexity_search_connector,
)
from processa.processa_connectors.operations import http as http_ops
from processa.processa_connectors.seed import import_manifest

ROLE = add_technical_research_agent_role.ROLE
REPO_OPERATIONS = ["get_repo", "get_tree", "list_releases"]


def _snapshot():
	return (
		frappe.get_all("BPMN Connector Operation", fields=["name", "connector", "operation_id", "sort_order", "modified"], order_by="name"),
		frappe.get_all("Custom DocPerm", filters={"role": ROLE}, fields=["name", "parent", "modified"], order_by="name"),
		frappe.get_all("BPMN Connector Role", filters={"parent": "perplexity_search"}, fields=["name", "role"]),
	)


def _roles(doctype):
	return {p.role for p in frappe.get_meta(doctype).permissions}


class TestConnectorAndRolePatches(FrappeTestCase):
	def test_perplexity_connector_has_bearer_auth_no_key_and_the_agent_role(self):
		seed_perplexity_search_connector.execute()
		add_technical_research_agent_role.execute()
		connector = frappe.get_doc("BPMN Connector", "perplexity_search")
		self.assertEqual(connector.execution_type, "HTTP Request")
		self.assertEqual(connector.base_url, "https://api.perplexity.ai")
		self.assertEqual(connector.auth_type, "Bearer Token")
		self.assertFalse(connector.get_password("auth_secret", raise_exception=False))
		self.assertIn(ROLE, [row.role for row in connector.allowed_roles])

	def test_every_patch_runs_twice_without_changes(self):
		import_manifest(seed_github_connector.GITHUB_CONNECTOR, overwrite=False)
		for patch_module in (
			seed_perplexity_search_connector,
			add_github_repo_read_operations,
			add_technical_research_agent_role,
		):
			patch_module.execute()
			before = _snapshot()
			patch_module.execute()
			self.assertEqual(_snapshot(), before, patch_module.__name__)

	def test_github_gets_the_repo_read_operations_after_the_existing_four(self):
		import_manifest(seed_github_connector.GITHUB_CONNECTOR, overwrite=False)
		frappe.db.delete("BPMN Connector Operation", {"connector": "github", "operation_id": ["in", REPO_OPERATIONS]})
		add_github_repo_read_operations.execute()
		rows = frappe.get_all(
			"BPMN Connector Operation", filters={"connector": "github", "operation_id": ["in", REPO_OPERATIONS]},
			fields=["operation_id", "sort_order"],
			order_by="sort_order",
		)
		self.assertEqual([r.operation_id for r in rows], REPO_OPERATIONS)
		self.assertEqual([r.sort_order for r in rows], [5, 6, 7])

	def test_the_role_reads_the_seven_doctypes_and_nothing_else(self):
		add_technical_research_agent_role.execute()
		rules = frappe.get_all(
			"Custom DocPerm", filters={"role": ROLE}, fields=["parent", "read", "write", "create", "delete", "submit", "cancel"]
		)
		self.assertEqual({r.parent for r in rules}, set(add_technical_research_agent_role.DOCTYPES))
		for rule in rules:
			self.assertEqual(rule.read, 1)
			self.assertEqual([rule.write, rule.create, rule.delete, rule.submit, rule.cancel], [0] * 5)

	def test_existing_roles_keep_their_access(self):
		before = {d: _roles(d) for d in add_technical_research_agent_role.DOCTYPES}
		add_technical_research_agent_role.execute()
		for doctype, roles in before.items():
			self.assertLessEqual(roles, _roles(doctype), doctype)


def _response(status=200, location=None, body=b"ok"):
	resp = MagicMock(status_code=status, encoding="utf-8")
	resp.headers = {"Location": location} if location else {"Content-Type": "text/plain"}
	resp.is_redirect = bool(location)
	resp.raw.read.return_value = body
	return resp


def _resolve(hostname):
	return [ipaddress.ip_address("10.0.0.5" if hostname == "internal.example" else "93.184.216.34")]


class TestFetchUrlRedirects(FrappeTestCase):
	def test_a_redirect_to_a_public_url_is_followed_and_the_final_url_returned(self):
		with patch.object(http_ops, "_resolve", _resolve), patch("requests.get") as get:
			get.side_effect = [_response(301, "https://b.example/page"), _response()]
			result = http_ops.fetch_url("https://a.example/start")
		self.assertTrue(result["ok"])
		self.assertEqual(result["url"], "https://b.example/page")
		self.assertEqual(get.call_count, 2)

	def test_a_redirect_to_an_internal_address_is_refused_and_not_requested(self):
		with patch.object(http_ops, "_resolve", _resolve), patch("requests.get") as get:
			get.side_effect = [_response(302, "http://internal.example/secret")]
			result = http_ops.fetch_url("https://a.example/start")
		self.assertFalse(result["ok"])
		self.assertIn("internal address", result["error"])
		self.assertEqual(get.call_count, 1)

	def test_a_redirect_loop_stops_after_five_redirects(self):
		with patch.object(http_ops, "_resolve", _resolve), patch("requests.get") as get:
			get.side_effect = lambda *a, **k: _response(302, "https://a.example/again")
			result = http_ops.fetch_url("https://a.example/start")
		self.assertFalse(result["ok"])
		self.assertEqual(get.call_count, 6)
