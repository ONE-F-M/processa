# Copyright (c) 2026, one-fm and contributors
"""The delegate_step tool of ProsAlly: its script, and the patch that adds the script and the prompt section."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a.guardrails import DelegationRefused
from processa.patches.v1_0 import add_prosally_delegate_step_tool as tool
from processa.patches.v1_0.add_prosally_delegate_step_tool import SCRIPT
from processa.tests.library import import_script

CONTEXT = {"element_id": "Task_1", "element_name": "Check the request"}


def run_tool(task_data: dict, delegate=None, context=None, map_name: str = "My Map") -> dict:
	"""Run the tool script the way the engine does: separate globals and locals, with its inputs as names."""
	result = {}
	scope = {
		"frappe": frappe,
		"result": result,
		"task_data": task_data,
		"context_docname": "CONV-1",
		"import_script": import_script,
	}
	context_patch = (
		{"side_effect": context} if isinstance(context, Exception) else {"return_value": context or CONTEXT}
	)
	with (
		patch(
			"processa.processa_engine.agent_runtime.turn_state.get_turn", return_value={"diagram_name": map_name}
		),
		patch.object(import_script("ProsAlly: Lib Step Context"), "build_step_context", **context_patch),
		patch("processa.a2a.step_jobs.delegate_step", delegate or (lambda *args: None)),
	):
		exec(SCRIPT, {}, scope)  # noqa: S102 - the tool script text is owned by this module
	return result


class TestDelegateStepScript(FrappeTestCase):
	def test_it_hands_the_step_to_the_agent_with_its_context_and_brief(self):
		calls = []
		out = run_tool(
			{"agent": "logix", "step_id": "Task_1", "brief": "Reject a request with no dates"},
			delegate=lambda *args: calls.append(args),
		)
		conversation, agent, step, brief, files, _delegating = calls[0]
		self.assertEqual(
			(conversation, agent, step, brief, files),
			("CONV-1", "logix", CONTEXT, "Reject a request with no dates", None),
		)
		self.assertIn("Handed step Task_1 to logix", out["output"])

	def test_a_missing_brief_hands_nothing_over(self):
		calls = []
		out = run_tool(
			{"agent": "logix", "step_id": "Task_1", "brief": " "}, delegate=lambda *args: calls.append(args)
		)
		self.assertEqual(calls, [])
		self.assertIn("Nothing was handed over", out["output"])

	def test_an_unsaved_map_hands_nothing_over(self):
		calls = []
		out = run_tool(
			{"agent": "logix", "step_id": "Task_1", "brief": "x"},
			delegate=lambda *args: calls.append(args),
			map_name="",
		)
		self.assertEqual(calls, [])
		self.assertIn("a saved map", out["output"])

	def test_a_refused_delegation_is_reported_to_the_model(self):
		def refuse(*args):
			raise DelegationRefused("ProsAlly may not hand work to that agent.", reason_code="not_allowed")

		out = run_tool({"agent": "logix", "step_id": "Task_1", "brief": "x"}, delegate=refuse)
		self.assertEqual(out["output"], "Nothing was handed over: ProsAlly may not hand work to that agent.")

	def test_a_step_that_is_not_on_the_saved_map_is_reported_to_the_model(self):
		calls = []
		out = run_tool(
			{"agent": "Docu Agent", "step_id": "Nope", "brief": "x"},
			delegate=lambda *args: calls.append(args),
			context=frappe.ValidationError("Element Nope is not on the saved map My Map."),
		)
		self.assertEqual(calls, [])
		self.assertIn("Element Nope is not on the saved map", out["output"])


class TestDelegateStepPatch(FrappeTestCase):
	def test_the_script_is_created_once_with_the_tool_text(self):
		frappe.db.delete("Server Script", {"name": tool.SCRIPT_NAME})
		tool._ensure_script()
		tool._ensure_script()
		self.assertEqual(frappe.db.count("Server Script", {"name": tool.SCRIPT_NAME}), 1)
		self.assertEqual(frappe.db.get_value("Server Script", tool.SCRIPT_NAME, "script"), tool.SCRIPT)

	def test_a_stale_script_text_is_replaced(self):
		tool._ensure_script()
		frappe.db.set_value("Server Script", tool.SCRIPT_NAME, "script", "# old")
		tool._ensure_script()
		self.assertEqual(frappe.db.get_value("Server Script", tool.SCRIPT_NAME, "script"), tool.SCRIPT)

	def test_the_prompt_gets_the_section_once(self):
		with (
			patch.object(frappe.db, "get_value", return_value="You are ProsAlly."),
			patch.object(frappe.db, "set_value") as set_value,
		):
			tool._steer_prompt("prosally")
		self.assertEqual(set_value.call_args.args[3], "You are ProsAlly." + tool.PROMPT_SECTION)
		with (
			patch.object(frappe.db, "get_value", return_value="x " + tool.PROMPT_MARKER),
			patch.object(frappe.db, "set_value") as set_value,
		):
			tool._steer_prompt("prosally")
		set_value.assert_not_called()

	def test_a_site_without_the_prosally_agent_is_left_alone(self):
		frappe.db.delete("Server Script", {"name": tool.SCRIPT_NAME})
		with patch.object(frappe.db, "get_value", return_value=None):
			tool.execute()
		self.assertFalse(frappe.db.exists("Server Script", tool.SCRIPT_NAME))
