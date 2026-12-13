"""Loading a process map from the BA site into the sandbox: the fetch, the agent re-pointing, the load, and the tool's records."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.agents_sandbox import baseline, map_loader
from processa.agents_sandbox.sandbox import ba_site, fast_actions
from processa.patches.v1_0 import add_testing_agent_load_process_map_tool as tool_patch
from processa.processa_connectors.operations import http

MAP = {"title": "Leave", "process_id": "leave", "xml_content": "<x/>"}


def fake_call(answers):
	def call(operation, params):
		calls.append((operation, params))
		return answers[operation]

	calls = []
	return call, calls


class TestFetch(unittest.TestCase):
	def test_it_finds_reads_and_exports_the_map_and_returns_all_of_it(self):
		call, calls = fake_call({
			"find_map": {"model": {"name": "MAP-1"}},
			"read_map": {"title": "Leave", "process_id": "leave", "xml": "<x/>"},
			"export_config": {"config": {"server_scripts": []}},
		})
		with patch.object(ba_site, "_call", call):
			found = ba_site.fetch(" leave ")
		self.assertEqual(found, {"title": "Leave", "process_id": "leave", "xml": "<x/>", "config": {"server_scripts": []}})
		self.assertEqual([c[0] for c in calls], ["find_map", "read_map", "export_config"])
		self.assertEqual(calls[0][1], {"process_id": "leave"})
		self.assertEqual(calls[2][1], {"xml": "<x/>", "name": "MAP-1"})

	def test_a_missing_map_empty_xml_bad_export_or_huge_map_is_refused(self):
		cases = [
			({"find_map": {"model": {}}}, "no map"),
			({"find_map": {"model": {"name": "M"}}, "read_map": {"xml": ""}}, "no XML"),
			({"find_map": {"model": {"name": "M"}}, "read_map": {"xml": "<x/>"}, "export_config": {"config": None}}, "no content"),
			({"find_map": {"model": {"name": "M"}}, "read_map": {"xml": "x" * 2_000_001}, "export_config": {"config": {}}}, "too large"),
		]
		for answers, text in cases:
			with patch.object(ba_site, "_call", fake_call(answers)[0]), self.assertRaisesRegex(ba_site.BASiteError, text):
				ba_site.fetch("leave")
		with self.assertRaisesRegex(ba_site.BASiteError, "required"):
			ba_site.fetch("  ")

	def test_a_connector_that_is_not_set_up_or_fails_is_reported_in_words(self):
		with patch.object(ba_site.manifest, "get_execution_spec", return_value=None), self.assertRaisesRegex(ba_site.BASiteError, "not set up"):
			ba_site._call("find_map", {})
		with patch.object(ba_site.manifest, "get_execution_spec", return_value=object()), \
				patch.object(ba_site.http, "execute", side_effect=http.ConnectorHTTPError("HTTP 401")), \
				self.assertRaisesRegex(ba_site.BASiteError, "HTTP 401"):
			ba_site._call("find_map", {})


class TestLoader(unittest.TestCase):
	def test_every_agent_goes_to_the_stub_provider_in_draft_and_keeps_its_own_model_name(self):
		config = map_loader.repoint({"agent_configurations": [{"name": "A", "ai_model": "Claude Opus", "ai_provider": "Anthropic",
			"lifecycle_status": "Active"}, {"name": "B", "lifecycle_status": "Active"}], "server_scripts": [{"name": "S"}]})
		self.assertEqual(config["agent_configurations"][0], {"name": "A", "ai_model": "Claude Opus", "ai_provider": baseline.PROVIDER,
			"lifecycle_status": "Draft"})
		self.assertEqual(config["agent_configurations"][1]["ai_model"], baseline.MODEL)  # no model named: the sandbox's own
		self.assertEqual(config["server_scripts"], [{"name": "S"}])
		self.assertEqual(map_loader.repoint({}), {})

	def test_each_model_name_is_made_once_switched_off_on_the_stub_provider(self):
		made = MagicMock(return_value=1)
		config = {"agent_configurations": [{"ai_model": "M1"}, {"ai_model": "M2"}, {"ai_model": "M1"}, {"name": "no model"}]}
		with patch.object(baseline, "_make", made):
			self.assertEqual(map_loader.ensure_models(config), 2)
		self.assertEqual([c.args[1] for c in made.call_args_list], ["M1", "M2"])
		self.assertEqual(made.call_args_list[0].args[2], {"model_name": "M1", "provider": baseline.PROVIDER, "enable_model": 0})
		with patch.object(baseline, "_make", made):
			self.assertEqual(map_loader.ensure_models({}), 0)

	def test_load_saves_the_map_under_the_test_process_imports_the_repointed_records_and_reports(self):
		save = MagicMock(return_value={"name": "MAP-9"})
		imp = MagicMock(return_value={"created": [{"name": "A"}], "skipped": [], "failed": [{"name": "B", "reason": "x"}],
			"needs_confirmation": [{"name": "C", "type": "Server Script", "incoming_data": {"big": 1}}]})
		with patch("processa.api.process_maps.import_bpmn", save), patch("processa.api.config_export_import.import_bpmn_config", imp), \
				patch.object(map_loader, "frappe", MagicMock()), patch.object(baseline, "_make", MagicMock(return_value=1)) as made:
			out = map_loader.load({"xml": "<x/>", "title": "Leave", "config": {"agent_configurations": [{"name": "A", "ai_model": "M"}]}})
		save.assert_called_once_with("<x/>", "Leave", baseline.PROCESS)
		made.assert_called_once()
		self.assertIn('"ai_model": "M"', imp.call_args.args[0])
		self.assertEqual(imp.call_args.args[1], "MAP-9")
		self.assertEqual(out["model"], "MAP-9")
		self.assertEqual(out["failed"][0]["name"], "B")
		self.assertEqual(out["needs_confirmation"], [{"name": "C", "type": "Server Script"}])  # the bulky incoming data is not echoed

	def fake_frappe(self, existing):
		"""A frappe whose AI Agent Configuration has these link fields, and where only the (doctype, name) pairs in `existing` exist."""
		fields = [SimpleNamespace(fieldname=f, fieldtype="Link", options=o) for f, o in (
			("feedback_owner", "User"), ("process_model", "BPMN Process Model"), ("compaction_model", "AI Model"), ("ai_model", "AI Model"),
			("agent_user", "User"))] + [SimpleNamespace(fieldname="notes", fieldtype="Data", options=None)]
		fake = MagicMock()
		fake.get_meta.return_value.fields = fields
		fake.db.exists.side_effect = lambda doctype, name: (doctype, name) in existing
		return fake

	def test_an_owner_a_map_or_a_memory_model_the_sandbox_lacks_is_cleared_and_the_rest_is_kept(self):
		record = {"name": "A", "feedback_owner": "boss@x.com", "process_model": "Other Map", "compaction_model": "Gone Model",
			"ai_model": "M", "agent_user": "a@agents", "notes": "n"}
		with patch.object(map_loader, "frappe", self.fake_frappe({("BPMN Process Model", "Mine")})):
			out = map_loader.drop_missing_links({"agent_configurations": [record, {"name": "B", "process_model": "Mine"}]})
		self.assertEqual(out["agent_configurations"][0], {"name": "A", "ai_model": "M", "agent_user": "a@agents", "notes": "n"})
		self.assertEqual(out["agent_configurations"][1], {"name": "B", "process_model": "Mine"})  # a link that does exist stays
		self.assertEqual(map_loader.drop_missing_links({}), {})

	def test_load_clears_the_missing_links_before_the_agents_are_imported(self):
		imp = MagicMock(return_value={})
		fake = self.fake_frappe({("BPMN Process Model", "MAP-9")})
		with patch("processa.api.process_maps.import_bpmn", MagicMock(return_value={"name": "MAP-9"})), \
				patch("processa.api.config_export_import.import_bpmn_config", imp), patch.object(map_loader, "frappe", fake), \
				patch.object(baseline, "_make", MagicMock(return_value=1)):
			map_loader.load({"xml": "<x/>", "config": {"agent_configurations": [{"name": "A", "ai_model": "M", "process_model": "MAP-9",
				"feedback_owner": "boss@x.com"}]}})
		sent = json.loads(imp.call_args.args[0])["agent_configurations"][0]
		self.assertNotIn("feedback_owner", sent)
		self.assertEqual(sent["process_model"], "MAP-9")  # the map just saved is there, so its own link stays

	def test_a_payload_without_xml_or_config_is_refused_before_anything_is_saved(self):
		save = MagicMock()
		with patch("processa.api.process_maps.import_bpmn", save):
			self.assertIn("error", map_loader.load({"xml": "", "config": {}}))
			self.assertIn("error", map_loader.load({"xml": "<x/>"}))
		save.assert_not_called()


class TestToolRecords(unittest.TestCase):
	def test_the_connector_has_only_the_three_read_operations(self):
		ops = {o["value"]: o["http"] for o in tool_patch.CONNECTOR_MANIFEST["operations"]}
		self.assertEqual(set(ops), {"find_map", "read_map", "export_config"})
		self.assertEqual({m["method"] for m in ops.values()} - {"GET", "POST"}, set())
		for http_spec in ops.values():
			self.assertTrue(http_spec["url"].startswith("/api/method/processa.api."))
		auth = tool_patch.CONNECTOR_MANIFEST["execution"]["auth"]
		self.assertEqual((auth["type"], auth["headerName"]), ("API Key Header", "Authorization"))

	def test_the_tool_is_a_fast_action_and_the_script_compiles_and_calls_it(self):
		self.assertIn("load_process_map", fast_actions.SPEC_TOOL_ACTIONS)
		compile(tool_patch.SCRIPT, "load_process_map", "exec")
		self.assertIn('"load_process_map"', tool_patch.SCRIPT)

	def test_the_prompt_step_goes_in_once_before_step_6_and_a_prompt_without_that_line_is_left_alone(self):
		new = tool_patch.patched("5. x\n6. Tag a test @ui y")
		self.assertTrue(new.index("5e.") < new.index("6. Tag"))
		self.assertIsNone(tool_patch.patched(new))
		self.assertIsNone(tool_patch.patched("5. x\n7. other"))


class TestLoadProcessMapOnTheMap(unittest.TestCase):
	MAP = (
		'<definitions><adHocSubProcess id="sandbox_tools" name="Tools"></adHocSubProcess><bpmndi:BPMNPlane>'
		'<bpmndi:BPMNShape id="d" bpmnElement="sandbox_tools" isExpanded="true"><ns4:Bounds x="380" y="420" width="970" height="490"/></bpmndi:BPMNShape>'
		"</bpmndi:BPMNPlane></definitions>"
	)

	def test_the_tool_is_added_once_and_asks_for_the_process_id(self):
		from processa.patches.v1_0 import add_testing_agent_load_process_map_tool as patch

		new = patch.map_xml(self.MAP)
		self.assertIn('<scriptTask id="load_process_map"', new)
		self.assertIn("&quot;required&quot;: [&quot;process_id&quot;]", new)
		self.assertIsNone(patch.map_xml(new))
		self.assertIsNone(patch.map_xml(""))

# Run by the Testing Agent acceptance suite.
