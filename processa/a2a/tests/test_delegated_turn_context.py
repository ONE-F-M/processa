# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""A delegated chat turn gets its agent's editor context and reply shaping, and may only propose form changes."""

from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a import local, task_store
from processa.a2a.tests.test_a2a_local import LocalDelegationCase
from processa.ai_agent_conversations.agui import stream
from processa.ai_agent_skills.tools.shape_tools import execute_shape
from processa.ai_agent_registry.definitions.logix import helpers as logix_helpers
from processa.api import docu, server_scripts
from processa.patches.v1_0 import expose_logix_and_docu_over_a2a

FORM_SCRIPT = 'frappe.ui.form.on("Note", {\n\tpublic(frm) {\n\t\tfrm.toggle_reqd("content", frm.doc.public);\n\t},\n});\n'
LIST_SCRIPT = 'frappe.listview_settings["Note"] = { add_fields: ["public"] };'


def echo_conversation(agent_id, text, conversation=None, context=None, **_):
	return {"response": "reply", "conversation": conversation}


def no_map_starts():
	"""Stop the site's active maps starting on the A2A Task and Chat Conversation rows a test inserts; returns the undo."""
	patcher = patch("processa.processa_engine.triggers._maybe_start_instance", return_value=None)
	patcher.start()
	return patcher.stop


class TestDelegatedChatTurn(LocalDelegationCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(no_map_starts())

	def delegate(self, **payload):
		agent_id = self.worker.agent_id
		builders = {agent_id: lambda ctx: {**ctx, "built": 1}}
		shapers = {agent_id: lambda result: {**result, "response": "SHAPED"}}
		with (
			patch.dict(stream._CONTEXT_BUILDERS, builders),
			patch.dict(stream._REPLY_SHAPERS, shapers),
			patch("processa.api.a2a.invoke_agent", side_effect=echo_conversation) as turn,
		):
			task = local.delegate(
				self.orchestrator.name, self.worker.name, "write it", extra_payload=payload or None
			)
		return task, turn.call_args

	def test_the_turn_runs_in_the_tasks_conversation_with_the_builder_context_and_files(self):
		task, call = self.delegate(context={"element_id": "Task_1"}, files=["/files/a.txt"])
		task.reload()
		self.assertTrue(task.conversation)
		self.assertEqual(call.kwargs["conversation"], task.conversation)
		self.assertEqual(
			call.kwargs["context"], {"element_id": "Task_1", "built": 1, "files": ["/files/a.txt"]}
		)

	def test_a_delegation_without_files_passes_none(self):
		_task, call = self.delegate(context={"element_id": "Task_1"})
		self.assertNotIn("files", call.kwargs["context"])

	def test_the_reply_is_shaped_before_it_is_stored(self):
		task, _call = self.delegate(context={})
		task.reload()
		self.assertIn("SHAPED", task.result)

	def test_the_conversation_belongs_to_the_task_and_no_other_does(self):
		task, _call = self.delegate(context={})
		task.reload()
		self.assertTrue(task_store.is_delegated_conversation(task.conversation))
		self.assertFalse(task_store.is_delegated_conversation("No Such Conversation"))
		self.assertFalse(task_store.is_delegated_conversation(None))


class TestProposeOnly(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("propose_only")
		frappe.set_user("Administrator")
		frappe.flags.a2a_propose_only = True
		self.addCleanup(frappe.flags.pop, "a2a_propose_only", None)

	def tearDown(self):
		frappe.db.rollback(save_point="propose_only")
		frappe.clear_cache(doctype="Note")

	def test_a_field_property_change_is_described_and_not_made(self):
		change = [{"fieldname": "content", "property": "label", "value": "Zz Proposed Label"}]
		lines = docu.apply_field_properties("Note", change)
		self.assertTrue(lines[0].startswith("Proposed, not applied"))
		self.assertFalse(
			frappe.db.exists("Property Setter", {"doc_type": "Note", "value": "Zz Proposed Label"})
		)

	def test_a_form_script_comes_back_as_text_and_is_not_saved(self):
		before = frappe.db.count("Client Script", {"dt": "Note", "view": "Form"})
		message = docu.apply_client_script("Note", FORM_SCRIPT)
		self.assertIn("Proposed, not applied", message)
		self.assertIn("toggle_reqd", message)
		self.assertEqual(frappe.db.count("Client Script", {"dt": "Note", "view": "Form"}), before)

	def test_a_list_script_comes_back_as_a_proposal_and_is_not_saved(self):
		before = frappe.db.count("Client Script", {"dt": "Note", "view": "List"})
		result = docu.apply_list_view_script("Note", LIST_SCRIPT)
		self.assertEqual(result["action"], "proposed")
		self.assertEqual(frappe.db.count("Client Script", {"dt": "Note", "view": "List"}), before)

	def test_a_form_definition_comes_back_as_a_proposal_and_no_doctype_is_created(self):
		name = "Zz Proposed Form " + frappe.generate_hash(length=6).upper()
		fields = [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}]
		ir = json.dumps(
			{"doctype_name": name, "app": "processa", "module": "Processa Engine", "fields": fields}
		)
		result = docu.apply_doctype(ir, confirm=1)
		self.assertEqual(result["status"], "proposed")
		self.assertFalse(frappe.db.exists("DocType", name))

	def test_without_the_flag_a_list_script_is_saved(self):
		frappe.flags.pop("a2a_propose_only", None)
		result = docu.apply_list_view_script("Note", LIST_SCRIPT)
		self.assertIn(result["action"], ("created", "updated"))


class TestToolRunnerSetsProposeOnly(FrappeTestCase):
	CONVERSATION = "ZZ-DELEGATED-CONVERSATION"

	def setUp(self):
		self.addCleanup(no_map_starts())
		name = "Zz Reads Propose Only"
		if not frappe.db.exists("Server Script", name):
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": name,
					"script_type": "API",
					"api_method": "zz_reads_propose_only",
					"script": 'result["ran"] = 1',
				}
			).insert(ignore_permissions=True)  # test fixture, no role under test
		self.script = name
		task = frappe.get_doc(
			{
				"doctype": "A2A Task",
				"direction": "Internal",
				"state": "submitted",
				"conversation": self.CONVERSATION,
			}
		)
		task.flags.ignore_links = True
		task.insert(ignore_permissions=True)  # test fixture, no role under test

	def flag_seen_by_the_script(self, doctype, docname):
		"""The propose-only flag at the moment the tool runner executes the script."""
		seen = []
		instance = frappe._dict(
			_service_task_extensions={},
			context_doctype=doctype,
			context_docname=docname,
			initiated_by="Administrator",
		)
		with patch(
			"processa.ai_agent_skills.tools.shape_tools.exec",
			create=True,
			side_effect=lambda *_: seen.append(frappe.flags.get("a2a_propose_only")),
		):
			execute_shape(instance, "task_p", {"serverScript": self.script}, {})
		return seen

	def test_a_tool_in_a_delegated_conversation_sees_propose_only_and_the_flag_is_restored(self):
		self.assertEqual(self.flag_seen_by_the_script("Chat Conversation", self.CONVERSATION), [True])
		self.assertFalse(frappe.flags.get("a2a_propose_only"))

	def test_a_tool_in_any_other_conversation_does_not(self):
		self.assertEqual(self.flag_seen_by_the_script("Chat Conversation", "ZZ-EDITOR-CONVERSATION"), [False])

	def test_a_tool_on_another_kind_of_record_does_not(self):
		self.assertEqual(self.flag_seen_by_the_script("A2A Task", self.CONVERSATION), [False])


class TestExposePatch(FrappeTestCase):
	def test_it_exposes_the_two_agents_and_leaves_a_site_without_them_unchanged(self):
		frappe.db.savepoint("expose_patch")
		self.addCleanup(frappe.db.rollback, save_point="expose_patch")
		expose_logix_and_docu_over_a2a.execute()
		for agent_id in expose_logix_and_docu_over_a2a.AGENT_IDS:
			name = frappe.db.get_value("AI Agent Configuration", {"agent_id": agent_id}, "name")
			if name:
				self.assertEqual(frappe.db.get_value("AI Agent Configuration", name, "a2a_exposed"), 1)


class TestBuildersGiveTheEditorContext(FrappeTestCase):
	def test_docu_adds_the_current_schema_of_an_existing_doctype(self):
		out = docu.build_docu_turn_context({"doctype": "Note"})
		self.assertIn("CURRENT DOCTYPE ('Note') AS IR", out["dialog_context"])
		self.assertIn('"fieldname": "content"', out["dialog_context"])

	def test_docu_marks_a_form_that_does_not_exist_yet_and_adds_no_schema(self):
		out = docu.build_docu_turn_context({"doctype": "Form That Does Not Exist"})
		self.assertIn("does not exist yet", out["dialog_context"])
		self.assertNotIn("CURRENT DOCTYPE", out["dialog_context"])

	def test_docu_adds_no_schema_when_the_step_names_no_doctype(self):
		out = docu.build_docu_turn_context({})
		self.assertNotIn("CURRENT DOCTYPE", out["dialog_context"])
		self.assertNotIn("does not exist yet", out["dialog_context"])

	def test_logix_adds_the_linked_script_libraries_step_functions_and_workflow_states(self):
		libraries = [{"name": "Shared Lib", "functions": ["add(a, b)"], "code": "def add(a, b): ..."}]
		steps = [{"step": "Check", "script": "Check Script", "functions": ["check()"]}]
		fake_script = frappe._dict(script="result['x'] = 1")
		with (
			patch.object(server_scripts.frappe.db, "exists", return_value=True),
			patch.object(server_scripts.frappe, "has_permission", return_value=True),
			patch.object(server_scripts.frappe, "get_doc", return_value=fake_script),
			patch.object(logix_helpers, "library_scripts", return_value=libraries),
			patch.object(logix_helpers, "step_functions", return_value=steps),
			patch.object(logix_helpers, "workflow_states", return_value=["Open (doc status 0)"]),
		):
			out = server_scripts.build_logix_turn_context(
				{"current_script": "My Script", "process_context": {"process_model": "Some Map"}}
			)
		self.assertEqual(out["current_script"], "My Script")
		self.assertEqual(out["original_script_content"], "result['x'] = 1")
		self.assertEqual(out["library_scripts"], libraries)
		self.assertEqual(out["step_functions"], steps)
		self.assertEqual(out["workflow_states"], ["Open (doc status 0)"])
		for text in ("CURRENT SERVER SCRIPT ('My Script')", "Shared Lib", "step Check"):
			self.assertIn(text, out["dialog_context"])

	def test_logix_drops_a_linked_script_the_user_cannot_read(self):
		with (
			patch.object(server_scripts.frappe.db, "exists", return_value=True),
			patch.object(server_scripts.frappe, "has_permission", return_value=False),
			patch.object(server_scripts.frappe, "log_error"),
		):
			out = server_scripts.build_logix_turn_context({"current_script": "Hidden Script"})
		self.assertEqual(out["current_script"], "")
		self.assertNotIn("original_script_content", out)
