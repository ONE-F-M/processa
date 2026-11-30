# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""A map's agent configurations travel with its config export, and come back through the same conflict dialog."""

import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.config_export_import import confirm_overwrite_config, export_bpmn_config, import_bpmn_config


def fixtures(test) -> SimpleNamespace:
	"""A tool, a skill using it, and two agents using the skill, named uniquely for this test.

	The Agent Creation map starts on every new configuration and commits, so the engine trigger is patched out.
	"""
	patcher = patch("processa.processa_engine.triggers.on_doc_event")
	patcher.start()
	test.addCleanup(patcher.stop)
	suffix = frappe.generate_hash(length=6)
	n = SimpleNamespace(
		SUFFIX=suffix,
		SCRIPT=f"Export Probe Script {suffix}",
		TOOL=f"Export Probe Tool {suffix}",
		SKILL=f"Export Probe Skill {suffix}",
		AGENT=f"Export Probe Agent {suffix}",
		DELEGATE=f"Export Probe Delegate {suffix}",
	)
	n.XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
  xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="d1">
  <bpmn:process id="p1" isExecutable="true">
    <bpmn:serviceTask id="run_agent" spiffworkflow:serviceType="ai_agent" spiffworkflow:aiAgentConfig="{n.AGENT}" />
    <bpmn:serviceTask id="delegate" spiffworkflow:serviceType="connector" spiffworkflow:connectorId="a2a"
      spiffworkflow:connectorParams='{{"agent": "{n.DELEGATE}", "instruction": "go"}}' />
  </bpmn:process>
</bpmn:definitions>"""
	frappe.get_doc(
		{
			"doctype": "Server Script",
			"__newname": n.SCRIPT,
			"script_type": "API",
			"api_method": f"export_probe_{suffix}",
			"script": "pass",
		}
	).insert()
	frappe.get_doc(
		{"doctype": "AI Agent Tool", "tool_name": n.TOOL, "description": "probe", "script": n.SCRIPT}
	).insert()
	frappe.get_doc(
		{
			"doctype": "AI Skill",
			"skill_name": n.SKILL,
			"description": "probe skill",
			"body": "Do the probe.",
			"resources": [{"resource_type": "Reference", "resource_name": "ref", "resource_value": "x"}],
			"allowed_tools": [{"tool": n.TOOL}],
		}
	).insert()
	for name in (n.AGENT, n.DELEGATE):
		frappe.get_doc(
			{
				"doctype": "AI Agent Configuration",
				"agent_name": name,
				"agent_id": frappe.scrub(name),
				"agent_framework": "Direct API",
				"agent_type": "Background",
				"enabled": 1,
				"system_prompt": "You probe.",
				"guardrails": [{"guardrail": "Never guess", "category": "Safety", "enabled": 1}],
				"examples": [{"input": "hi", "expected_output": "hello", "enabled": 1}],
				"enabled_skills": [{"skill": n.SKILL}],
			}
		).insert()
	return n


def renamed(n, payload: dict) -> dict:
	"""The export with every agent record renamed, so it imports as new records."""
	text = json.dumps(payload)
	for name in (n.TOOL, n.SKILL, n.AGENT, n.DELEGATE):
		text = text.replace(name, f"{name} copy")
	# agent_id is unique on its own, so the copies need their own.
	for name in (n.AGENT, n.DELEGATE):
		text = text.replace(f'"{frappe.scrub(name)}"', f'"{frappe.scrub(name + " copy")}"')
	return json.loads(text)


def names(rows, type_name):
	return {r["name"] for r in rows if r["type"] == type_name}


class TestExportCarriesAgents(FrappeTestCase):
	def setUp(self):
		self.n = fixtures(self)

	def test_the_agent_its_skill_its_tool_and_the_tool_script_are_exported(self):
		n = self.n
		out = export_bpmn_config(n.XML)

		self.assertEqual({c["name"] for c in out["agent_configurations"]}, {n.AGENT, n.DELEGATE})
		agent = next(c for c in out["agent_configurations"] if c["name"] == n.AGENT)
		self.assertEqual(agent["guardrails"][0]["guardrail"], "Never guess")
		self.assertEqual(agent["examples"][0]["expected_output"], "hello")
		self.assertEqual(agent["enabled_skills"][0]["skill"], n.SKILL)
		self.assertNotIn("owner", agent)
		self.assertNotIn("parent", agent["guardrails"][0])
		self.assertEqual([s["name"] for s in out["ai_skills"]], [n.SKILL])
		self.assertEqual(out["ai_skills"][0]["allowed_tools"][0]["tool"], n.TOOL)
		self.assertEqual([t["name"] for t in out["agent_tools"]], [n.TOOL])
		self.assertIn(n.SCRIPT, [s["name"] for s in out["server_scripts"]])
		self.assertEqual(out["counts"]["agent_configurations"], 2)
		self.assertEqual(out["counts"]["ai_skills"], 1)
		self.assertEqual(out["counts"]["agent_tools"], 1)

	def test_a_map_without_agents_exports_empty_agent_lists(self):
		n = self.n
		xml = n.XML.replace(f'spiffworkflow:aiAgentConfig="{n.AGENT}"', "").replace(n.DELEGATE, "")
		out = export_bpmn_config(xml)

		self.assertEqual(out["agent_configurations"], [])
		self.assertEqual(out["counts"]["agent_configurations"], 0)


class TestImportAgents(FrappeTestCase):
	def setUp(self):
		self.n = fixtures(self)
		self.payload = export_bpmn_config(self.n.XML)
		patcher = patch("frappe.db.commit")
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_missing_records_are_created_with_their_child_rows(self):
		n = self.n
		result = import_bpmn_config(json.dumps(renamed(n, self.payload)))

		self.assertEqual(names(result["created"], "AI Agent Tool"), {f"{n.TOOL} copy"})
		self.assertEqual(names(result["created"], "AI Skill"), {f"{n.SKILL} copy"})
		self.assertEqual(
			names(result["created"], "AI Agent Configuration"), {f"{n.AGENT} copy", f"{n.DELEGATE} copy"}
		)
		self.assertEqual(result["failed"], [])
		agent = frappe.get_doc("AI Agent Configuration", f"{n.AGENT} copy")
		self.assertEqual(agent.guardrails[0].guardrail, "Never guess")
		self.assertEqual(agent.enabled_skills[0].skill, f"{n.SKILL} copy")
		self.assertEqual(
			frappe.get_doc("AI Skill", f"{n.SKILL} copy").allowed_tools[0].tool, f"{n.TOOL} copy"
		)

	def test_identical_records_are_skipped(self):
		n = self.n
		result = import_bpmn_config(json.dumps(self.payload))

		self.assertEqual(names(result["skipped"], "AI Agent Configuration"), {n.AGENT, n.DELEGATE})
		self.assertEqual(names(result["skipped"], "AI Skill"), {n.SKILL})
		self.assertEqual(result["needs_confirmation"], [])

	def test_a_changed_record_waits_for_the_user_and_overwrite_replaces_its_rows(self):
		n = self.n
		agent = next(c for c in self.payload["agent_configurations"] if c["name"] == n.AGENT)
		agent["guardrails"] = [{"guardrail": "Always cite", "category": "Safety", "enabled": 1}]

		result = import_bpmn_config(json.dumps(self.payload))

		pending = [i for i in result["needs_confirmation"] if i["type"] == "AI Agent Configuration"]
		self.assertEqual([i["name"] for i in pending], [n.AGENT])
		self.assertIn("Never guess", pending[0]["existing_text"])
		self.assertIn("Always cite", pending[0]["incoming_text"])
		self.assertEqual(
			frappe.get_doc("AI Agent Configuration", n.AGENT).guardrails[0].guardrail, "Never guess"
		)

		confirm_overwrite_config(
			json.dumps(
				[{"doctype": "AI Agent Configuration", "name": n.AGENT, "data": pending[0]["incoming_data"]}]
			)
		)

		rows = frappe.get_doc("AI Agent Configuration", n.AGENT).guardrails
		self.assertEqual([r.guardrail for r in rows], ["Always cite"])

	def test_a_record_the_site_cannot_save_is_reported_and_the_rest_still_land(self):
		n = self.n
		payload = renamed(n, self.payload)
		payload["agent_configurations"][0]["ai_model"] = f"No Such Model {n.SUFFIX}"

		result = import_bpmn_config(json.dumps(payload))

		failed = result["failed"]
		self.assertEqual([f["type"] for f in failed], ["AI Agent Configuration"])
		self.assertIn("No Such Model", failed[0]["reason"])
		self.assertEqual(len(names(result["created"], "AI Agent Configuration")), 1)
		self.assertTrue(frappe.db.exists("AI Skill", f"{n.SKILL} copy"))

	def test_overwrite_refuses_a_doctype_outside_the_agent_set(self):
		with self.assertRaises(frappe.ValidationError):
			confirm_overwrite_config(
				json.dumps([{"doctype": "Server Script", "name": self.n.SCRIPT, "data": {}}])
			)

	def test_overwrite_refuses_a_user_without_write_access(self):
		user = frappe.get_doc(
			{"doctype": "User", "email": f"export-probe-{self.n.SUFFIX}@example.com", "first_name": "Probe"}
		).insert()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(user.name)

		with self.assertRaises(frappe.PermissionError):
			confirm_overwrite_config(
				json.dumps([{"doctype": "AI Agent Configuration", "name": self.n.AGENT, "data": {}}])
			)


class TestAgentUsersTravelWithTheirAgents(FrappeTestCase):
	"""The user an agent runs as goes out with it, and comes in only where the site lacks it."""

	def setUp(self):
		self.n = fixtures(self)
		self.email = f"export_probe_{self.n.SUFFIX}@agents.processa"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": self.email,
				"first_name": "Export Probe",
				"last_name": "(agent)",
				"user_type": "System User",
				"send_welcome_email": 0,
				"roles": [{"role": "Process Owner"}],
			}
		).insert()
		frappe.db.set_value("AI Agent Configuration", self.n.AGENT, "agent_user", self.email)
		patcher = patch("frappe.db.commit")
		patcher.start()
		self.addCleanup(patcher.stop)
		self.addCleanup(frappe.set_user, "Administrator")

	def _payload_for_a_new_site(self):
		"""The export as a site without the agent's user would receive it: the user renamed, the agent pointing at it."""
		payload = renamed(self.n, export_bpmn_config(self.n.XML))
		return json.loads(json.dumps(payload).replace(self.email, f"copy_{self.email}"))

	def test_the_agent_user_is_exported_with_its_roles_and_nothing_private(self):
		out = export_bpmn_config(self.n.XML)

		self.assertEqual(
			out["agent_users"],
			[
				{
					"name": self.email,
					"first_name": "Export Probe",
					"last_name": "(agent)",
					"user_type": "System User",
					"roles": ["Process Owner"],
				}
			],
		)
		self.assertEqual(out["counts"]["agent_users"], 1)

	def test_a_missing_agent_user_is_created_with_its_roles_before_its_agent(self):
		result = import_bpmn_config(json.dumps(self._payload_for_a_new_site()))

		copy = f"copy_{self.email}"
		self.assertEqual(names(result["created"], "User"), {copy})
		self.assertIn(f"{self.n.AGENT} copy", names(result["created"], "AI Agent Configuration"))
		self.assertEqual(frappe.db.get_value("AI Agent Configuration", f"{self.n.AGENT} copy", "agent_user"), copy)
		self.assertIn("Process Owner", frappe.get_roles(copy))
		self.assertEqual(result["failed"], [])

	def test_an_agent_user_that_exists_is_neither_overwritten_nor_given_new_roles(self):
		payload = export_bpmn_config(self.n.XML)
		payload["agent_users"][0]["roles"] = ["System Manager"]
		payload["agent_users"][0]["first_name"] = "Changed"

		result = import_bpmn_config(json.dumps(payload))

		self.assertEqual(names(result["skipped"], "User"), {self.email})
		self.assertNotIn("System Manager", frappe.get_roles(self.email))
		self.assertEqual(frappe.db.get_value("User", self.email, "first_name"), "Export Probe")

	def test_only_a_system_manager_can_create_an_agent_user(self):
		person = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"export-person-{self.n.SUFFIX}@example.com",
				"first_name": "Person",
				"roles": [{"role": "Process Owner"}],
			}
		).insert()
		payload = self._payload_for_a_new_site()
		frappe.set_user(person.name)

		result = import_bpmn_config(json.dumps(payload))

		frappe.set_user("Administrator")
		self.assertEqual(names(result["failed"], "User"), {f"copy_{self.email}"})
		self.assertFalse(frappe.db.exists("User", f"copy_{self.email}"))

	def test_a_role_this_site_lacks_is_reported_and_the_user_is_still_created(self):
		payload = self._payload_for_a_new_site()
		payload["agent_users"][0]["roles"].append(f"No Such Role {self.n.SUFFIX}")

		result = import_bpmn_config(json.dumps(payload))

		copy = f"copy_{self.email}"
		self.assertEqual(names(result["created"], "User"), {copy})
		self.assertIn(f"No Such Role {self.n.SUFFIX}", next(f["reason"] for f in result["failed"] if f["type"] == "User roles"))
		self.assertIn("Process Owner", frappe.get_roles(copy))

	def test_administrator_is_never_granted_from_a_file(self):
		payload = self._payload_for_a_new_site()
		payload["agent_users"][0]["roles"].append("Administrator")

		import_bpmn_config(json.dumps(payload))

		self.assertNotIn("Administrator", frappe.get_roles(f"copy_{self.email}"))


class TestScriptApprovalsTravelWithTheMap(FrappeTestCase):
	def setUp(self):
		# The import commits; with commit patched out each test's records roll back.
		for target in ("processa.processa_engine.triggers.on_doc_event", "frappe.db.commit"):
			patcher = patch(target)
			patcher.start()
			self.addCleanup(patcher.stop)
		suffix = frappe.generate_hash(length=6)
		self.process = f"Approval Export Probe {suffix}"
		self.script = f"Approval Export Script {suffix}"
		self.model = f"Approval Export Map {suffix}"
		frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": self.process,
				"description": "x",
				"process_owner": "Administrator",
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": self.script,
				"script_type": "API",
				"api_method": frappe.scrub(self.script),
				"script": "result['ok'] = 1",
			}
		).db_insert()
		self.xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
  xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="d1">
  <bpmn:process id="p1" isExecutable="true">
    <bpmn:scriptTask id="check" name="Check" spiffworkflow:serverScript="{self.script}" />
  </bpmn:process>
</bpmn:definitions>"""
		frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"name": self.model,
				"title": self.model,
				"process_id": f"approval_export_{suffix}",
				"version": 1,
				"bpmn_xml": self.xml,
				"process_name": self.process,
			}
		).db_insert()
		self.approved = self.request("check", "Approved", "frappe.get_all")
		self.request("check", "Pending Review", "frappe.db.sql")
		self.request("gone_task", "Approved", "frappe.get_doc")

	def request(self, task, status, item):
		doc = frappe.get_doc(
			{
				"doctype": "Script Approval Request",
				"process_name": self.process,
				"script_task": task,
				"server_script": self.script,
				"status": status,
				"approved_by": "Administrator",
				"requested_items": [{"category": "Processa backend", "item_name": item, "lines": "1"}],
			}
		)
		doc.set_new_name()
		doc.set_parent_in_children()
		doc.db_insert()
		for row in doc.requested_items:
			row.db_insert()
		return doc.name

	def exported(self):
		return export_bpmn_config(self.xml, self.model)["script_approval_requests"]

	def test_only_the_approved_requests_for_the_maps_script_tasks_are_exported(self):
		requests = self.exported()
		self.assertEqual([r["name"] for r in requests], [self.approved])
		self.assertEqual(requests[0]["process_name"], self.process)
		self.assertEqual([i["item_name"] for i in requests[0]["requested_items"]], ["frappe.get_all"])
		self.assertEqual(export_bpmn_config(self.xml)["script_approval_requests"], [])

	def test_an_approval_lands_approved_on_a_site_without_it_and_is_skipped_the_second_time(self):
		payload = {
			"export_metadata": {"source_site": "ba.example"},
			"script_approval_requests": self.exported(),
		}
		frappe.delete_doc("Script Approval Request", self.approved, force=True)
		from processa.ai_agent_security.code_checks.script_gate import approved_request_names

		self.assertNotIn("frappe.get_all", approved_request_names(self.process, "check", self.script))

		result = import_bpmn_config(json.dumps(payload))

		created = sorted(names(result["created"], "Script Approval Request"))
		self.assertEqual(len(created), 1)
		doc = frappe.get_doc("Script Approval Request", created[0])
		self.assertEqual((doc.status, doc.source), ("Approved", "Imported"))
		self.assertIn("ba.example", doc.decision_note)
		self.assertIn("frappe.get_all", approved_request_names(self.process, "check", self.script))
		again = import_bpmn_config(json.dumps(payload))
		self.assertEqual(again["created"], [])
		self.assertEqual(len(names(again["skipped"], "Script Approval Request")), 1)

	def import_as(self, roles):
		payload = {"script_approval_requests": self.exported()}
		frappe.delete_doc("Script Approval Request", self.approved, force=True)
		user = f"approval-importer-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": user, "first_name": "Importer", "send_welcome_email": 0}
		).insert()
		frappe.get_doc("User", user).add_roles(*roles)
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		return import_bpmn_config(json.dumps(payload))

	def test_only_a_system_manager_or_business_analyst_can_import_an_approval(self):
		result = self.import_as([])

		self.assertEqual(result["created"], [])
		self.assertIn("Business Analyst", result["failed"][0]["reason"])

	def test_a_business_analyst_can_import_an_approval(self):
		result = self.import_as(["Business Analyst"])

		self.assertEqual(result["failed"], [])
		self.assertEqual(len(names(result["created"], "Script Approval Request")), 1)

	def test_an_approval_for_a_script_this_site_lacks_is_reported(self):
		payload = {"script_approval_requests": self.exported()}
		payload["script_approval_requests"][0]["server_script"] = "No Such Script"

		result = import_bpmn_config(json.dumps(payload))

		self.assertEqual(result["created"], [])
		self.assertIn("Server Script", result["failed"][0]["reason"])

	def test_an_approval_waits_while_its_script_differs_on_this_site(self):
		payload = {
			"server_scripts": [{"name": self.script, "script": "result['ok'] = 2"}],
			"script_approval_requests": self.exported(),
		}
		frappe.delete_doc("Script Approval Request", self.approved, force=True)

		result = import_bpmn_config(json.dumps(payload))

		self.assertEqual(names(result["created"], "Script Approval Request"), set())
		self.assertIn("confirm the overwrite", result["failed"][0]["reason"])

	def test_an_imported_approval_starts_no_review(self):
		payload = {"script_approval_requests": self.exported()}
		frappe.delete_doc("Script Approval Request", self.approved, force=True)

		with patch("processa.processa_engine.triggers.on_doc_event") as trigger:
			result = import_bpmn_config(json.dumps(payload))

		name = sorted(names(result["created"], "Script Approval Request"))[0]
		self.assertFalse(
			[c for c in trigger.call_args_list if c.args[0].doctype == "Script Approval Request"]
		)
		self.assertEqual(frappe.db.get_value("Script Approval Request", name, "status"), "Approved")

	def test_an_approval_belongs_to_the_process_of_the_map_it_is_imported_into(self):
		payload = {"script_approval_requests": self.exported()}
		payload["script_approval_requests"][0]["process_name"] = "A Process Only The Source Site Has"
		target = f"Approval Import Target {frappe.generate_hash(length=6)}"
		frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": target,
				"description": "x",
				"process_owner": "Administrator",
			}
		).insert()
		frappe.db.set_value("BPMN Process Model", self.model, "process_name", target)
		from processa.ai_agent_security.code_checks.script_gate import approved_request_names

		result = import_bpmn_config(json.dumps(payload), self.model)

		self.assertEqual(result["failed"], [])
		self.assertIn("frappe.get_all", approved_request_names(target, "check", self.script))
