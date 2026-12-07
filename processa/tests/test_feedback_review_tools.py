# Copyright (c) 2026, one-fm and contributors
"""The Feedback Review Agent's read tools, run the way the map engine runs a Server Script tool."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import add_feedback_review_tools

DATA = Path(add_feedback_review_tools.__file__).parent / "data"
TOOLS_MODULE = "processa.ai_agent_registry.definitions.frontend_agent.tools"


def run_tool(tool, **arguments):
	result = {}
	code = (DATA / f"feedback_review_{tool}.py").read_text()
	exec(code, {"frappe": frappe, "_": frappe._, "task_data": arguments, "result": result})
	return result


def settings(**values):
	values.setdefault("production_url", "https://production.example.com")
	values.setdefault("connect_to_production", 1)
	return SimpleNamespace(get_password=lambda field, raise_exception=True: "secret-" + field, **values)


class TestFeedbackReviewTools(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def make_feedback(self):
		conversation = frappe.get_doc({"doctype": "Chat Conversation"}).insert()
		for text in ("first question", "first answer"):
			frappe.get_doc(
				{
					"doctype": "Chat Message",
					"conversation": conversation.name,
					"message_type": "User",
					"text": text,
				}
			).insert()
		reply = frappe.get_doc(
			{
				"doctype": "Chat Message",
				"conversation": conversation.name,
				"message_type": "Bot",
				"text": "the reply",
			}
		).insert()
		run = frappe.get_doc(
			{
				"doctype": "AI Agent Run",
				"bpmn_id": "agent",
				"status": "Error",
				"started_at": frappe.utils.now(),
			}
		).insert()
		for index, (tool, status) in enumerate((("read_file", "Success"), ("write_file", "Error"))):
			frappe.get_doc(
				{
					"doctype": "AI Agent Step",
					"run": run.name,
					"step_index": index,
					"role": "assistant",
					"tool_calls": [
						{
							"tool_name": tool,
							"status": status,
							"tool_args": '{"path": "a.py"}',
							"tool_result": "x" * 5000,
						}
					],
				}
			).insert()
		return frappe.get_doc(
			{
				"doctype": "AI Response Feedback",
				"rating": "Negative",
				"rated_by": "Administrator",
				"message": reply.name,
				"conversation": conversation.name,
				"agent_run": run.name,
				"user_message": "first question",
				"output": "the reply",
				"comment": "It wrote the wrong file.",
				"reasons": [{"reason": "Inaccurate"}, {"reason": "Incomplete"}],
			}
		).insert()

	def test_feedback_details_carry_the_reasons_and_the_tool_calls_in_step_order(self):
		feedback = self.make_feedback()
		details = run_tool("get_feedback_details", feedback=feedback.name)
		self.assertEqual(details["reasons"], ["Inaccurate", "Incomplete"])
		self.assertEqual([c["tool_name"] for c in details["tool_calls"]], ["read_file", "write_file"])
		self.assertEqual(details["tool_calls"][1]["status"], "Error")
		self.assertEqual(details["tool_calls"][0]["arguments"], '{"path": "a.py"}')
		self.assertEqual(len(details["tool_calls"][0]["result"]), 4000)
		self.assertEqual([m["text"] for m in details["earlier_messages"]], ["first question", "first answer"])
		self.assertIn("write_file", details["run_errors"])
		self.assertEqual(details["comment"], "It wrote the wrong file.")

	def test_an_unknown_feedback_is_reported_not_raised(self):
		self.assertIn(
			"No AI Response Feedback", run_tool("get_feedback_details", feedback="missing")["error"]
		)

	def test_a_path_outside_apps_is_refused_and_nothing_is_read(self):
		with patch(f"{TOOLS_MODULE}.list_files") as list_files:
			listed = run_tool("list_code_files", prefix="../x")
			read = run_tool("read_code_file", path="../x.py")
		self.assertIn("outside the apps directory", listed["error"])
		self.assertIn("outside the apps directory", read["error"])
		self.assertNotIn("content", read)
		list_files.assert_not_called()

	def test_list_code_files_stops_at_500_and_keeps_to_the_prefix(self):
		paths = [f"processa/processa/f{i}.py" for i in range(600)] + ["processa/frontend/a.vue"]
		with (
			patch(f"{TOOLS_MODULE}.resolve", return_value=("/abs", "")),
			patch(f"{TOOLS_MODULE}.list_files", return_value=paths) as list_files,
		):
			listed = run_tool("list_code_files", prefix="processa/processa")
		list_files.assert_called_once_with(["processa"])
		self.assertEqual(len(listed["files"]), 500)
		self.assertEqual(listed["total"], 600)
		self.assertTrue(listed["truncated"])
		self.assertNotIn("processa/frontend/a.vue", listed["files"])

	def test_search_code_gives_the_path_and_line_of_each_match_up_to_50(self):
		paths = ["processa/processa/a.py", "processa/processa/b.py", "processa/frontend/c.vue"]
		texts = {
			"processa/processa/a.py": "import frappe\nTOOLS = (\n",
			"processa/processa/b.py": "TOOLS = (\n" * 60,
			"processa/frontend/c.vue": "TOOLS = (\n",
		}
		with (
			patch(f"{TOOLS_MODULE}.resolve", return_value=("/abs", "")),
			patch(f"{TOOLS_MODULE}.list_files", return_value=paths),
			patch(
				f"{TOOLS_MODULE}.read_text",
				side_effect=lambda p: {"ok": True, "path": p, "content": texts[p]},
			),
		):
			found = run_tool("search_code", text="TOOLS = (", prefix="processa/processa")
		self.assertEqual(
			found["matches"][0], {"path": "processa/processa/a.py", "line": 2, "text": "TOOLS = ("}
		)
		self.assertEqual(len(found["matches"]), 50)
		self.assertNotIn("processa/frontend/c.vue", {m["path"] for m in found["matches"]})
		self.assertTrue(found["truncated"])

	def test_recent_commits_returns_the_github_error_as_text(self):
		with (
			patch("frappe.get_single", return_value=settings()),
			patch("frappe.integrations.utils.make_get_request", side_effect=Exception("403 Forbidden")),
		):
			commits = run_tool("recent_commits", repo="processa", path="processa/api.py", since="2026-12-01")
		self.assertEqual(commits["error"], "GitHub returned an error: 403 Forbidden")

	def test_recent_commits_asks_github_for_staging_after_the_date(self):
		reply = [
			{"sha": "a" * 40, "commit": {"committer": {"date": "2026-12-02T10:00:00Z"}, "message": "fix it"}}
		]
		with (
			patch("frappe.get_single", return_value=settings()),
			patch("frappe.integrations.utils.make_get_request", return_value=reply) as request,
		):
			commits = run_tool("recent_commits", repo="processa", path="processa/api.py", since="2026-12-01")
		self.assertEqual(
			commits["commits"], [{"sha": "a" * 12, "date": "2026-12-02T10:00:00Z", "message": "fix it"}]
		)
		self.assertEqual(request.call_args.args[0], "https://api.github.com/repos/ONE-F-M/processa/commits")
		self.assertEqual(
			request.call_args.kwargs["params"],
			{"sha": "staging", "path": "processa/api.py", "since": "2026-12-01T00:00:00Z"},
		)

	def test_a_repository_name_with_a_slash_is_refused(self):
		with patch("frappe.integrations.utils.make_get_request") as request:
			commits = run_tool("recent_commits", repo="processa/../../user", path="a.py", since="2026-12-01")
		self.assertIn("is not a repository name", commits["error"])
		request.assert_not_called()

	def test_search_work_items_returns_the_production_error_as_text(self):
		with (
			patch("frappe.get_single", return_value=settings()),
			patch("frappe.integrations.utils.make_get_request", side_effect=Exception("401 Unauthorized")),
		):
			found = run_tool("search_work_items", keywords="feedback")
		self.assertEqual(found["error"], "Production returned an error: 401 Unauthorized")

	def test_search_work_items_searches_nothing_while_connect_to_production_is_off(self):
		with (
			patch("frappe.get_single", return_value=settings(connect_to_production=0)),
			patch("frappe.integrations.utils.make_get_request") as request,
		):
			found = run_tool("search_work_items", keywords="feedback")
		self.assertIn("Connect to Production is off", found["error"])
		request.assert_not_called()

	def test_search_work_items_takes_done_items_only_from_the_last_30_days(self):
		row = {"name": "TASK-1", "title": "Feedback tools", "status": "Open", "sprint": "S1", "modified": "x"}
		with (
			patch("frappe.get_single", return_value=settings()),
			patch("frappe.integrations.utils.make_get_request", return_value={"data": [row]}) as request,
		):
			found = run_tool("search_work_items", keywords="feedback")
		open_call, done_call = (
			frappe.parse_json(c.kwargs["params"]["filters"]) for c in request.call_args_list
		)
		self.assertIn(["status", "!=", "Done"], open_call)
		recent = str(frappe.utils.add_days(frappe.utils.nowdate(), -30))
		self.assertEqual(
			done_call, [["project", "=", "AI"], ["status", "=", "Done"], ["modified", ">=", recent]]
		)
		self.assertEqual(request.call_args.args[0], "https://production.example.com/api/resource/Work Item")
		self.assertEqual(
			request.call_args.kwargs["headers"]["Authorization"],
			"token secret-production_api_key:secret-production_api_secret",
		)
		self.assertEqual(len(found["work_items"]), 2)

	def make_agent_with_map(self):
		probe = frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": "Feedback Review Probe Script",
				"script_type": "API",
				"api_method": "feedback_review_probe_script",
				"script": "result['x'] = 1",
			}
		).insert()
		xml = (
			'<?xml version="1.0" encoding="UTF-8"?>'
			'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"'
			' xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="d">'
			'<bpmn:process id="feedback_review_probe" isExecutable="true">'
			'<bpmn:startEvent id="start"/>'
			f'<bpmn:scriptTask id="probe" spiffworkflow:serverScript="{probe.name}"/>'
			'<bpmn:serviceTask id="ask" spiffworkflow:aiAgentConfig="Feedback Review Probe Helper"/>'
			"</bpmn:process></bpmn:definitions>"
		)
		model = frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"title": "Feedback Review Probe Map",
				"process_id": "feedback_review_probe",
				"version": 1,
				"bpmn_xml": xml,
			}
		).insert()
		agent = frappe.get_doc(
			{
				"doctype": "AI Agent Configuration",
				"agent_name": "Feedback Review Probe Agent",
				"agent_id": "feedback_review_probe_agent",
				"agent_framework": "Direct API",
				"system_prompt": "You review feedback.",
				"process_model": model.name,
				"guardrails": [{"guardrail": "Never write.", "enabled": 1}],
				"constants": [{"constant_name": "repo", "constant_value": "processa"}],
				"sub_prompts": [
					{"sub_agent_id": "judge", "sub_agent_name": "Judge", "prompt_text": "Decide."}
				],
				"examples": [{"input": "bad reply", "expected_output": "dismiss", "enabled": 1}],
			}
		).insert()
		return agent, model, probe

	def test_agent_setup_gives_the_prompts_and_what_the_map_links(self):
		agent, model, probe = self.make_agent_with_map()
		setup = run_tool("get_agent_setup", agent=agent.name)
		self.assertEqual(setup["system_prompt"], "You review feedback.")
		self.assertEqual(setup["guardrails"][0]["guardrail"], "Never write.")
		self.assertEqual(setup["constants"], [{"name": "repo", "value": "processa"}])
		self.assertEqual(setup["sub_prompts"], [{"name": "Judge", "prompt": "Decide."}])
		self.assertEqual(setup["examples"][0]["expected_output"], "dismiss")
		self.assertEqual(setup["process_model"], model.name)
		self.assertIn("Feedback Review Probe Map", setup["map_digest"])
		self.assertEqual(setup["server_scripts"], [probe.name])
		self.assertEqual(setup["agent_configurations"], ["Feedback Review Probe Helper"])

	def test_recent_map_changes_gives_versions_and_script_edits_after_the_date(self):
		_agent, model, probe = self.make_agent_with_map()
		frappe.get_doc(
			{"doctype": "BPMN Diagram Version", "model": model.name, "version_name": "v2"}
		).insert()
		probe.script = "result['x'] = 2"
		probe.save(ignore_version=False)
		yesterday = str(frappe.utils.add_days(frappe.utils.nowdate(), -1))
		changes = run_tool("recent_map_changes", model=model.name, since=yesterday)
		self.assertEqual([v["version_name"] for v in changes["diagram_versions"]], ["v2"])
		self.assertEqual(changes["server_scripts"], [probe.name])
		self.assertEqual(changes["script_edits"][0]["script"], probe.name)
		self.assertIn("result['x'] = 2", changes["script_edits"][0]["change"])
		tomorrow = str(frappe.utils.add_days(frappe.utils.nowdate(), 1))
		later = run_tool("recent_map_changes", model=model.name, since=tomorrow)
		self.assertEqual((later["diagram_versions"], later["script_edits"]), ([], []))

	def test_get_server_script_returns_its_code_and_type(self):
		add_feedback_review_tools.execute()
		script = run_tool("get_server_script", script="AI Feedback Review Tool - search_code")
		self.assertEqual(script["script_type"], "API")
		self.assertEqual(script["code"], (DATA / "feedback_review_search_code.py").read_text())

	def test_running_the_patch_twice_keeps_nine_scripts_and_restores_edited_code(self):
		add_feedback_review_tools.execute()
		frappe.db.set_value(
			"Server Script", "AI Feedback Review Tool - search_code", "script", "result['x'] = 1"
		)
		add_feedback_review_tools.execute()
		names = frappe.get_all(
			"Server Script", filters={"name": ["like", "AI Feedback Review Tool - %"]}, pluck="name"
		)
		self.assertEqual(len(names), 9)
		self.assertEqual(
			frappe.db.get_value("Server Script", "AI Feedback Review Tool - search_code", "script"),
			(DATA / "feedback_review_search_code.py").read_text(),
		)
		self.assertEqual(
			frappe.db.get_value("Server Script", "AI Feedback Review Tool - search_code", "api_method"),
			"feedback_review_search_code",
		)
