# Copyright (c) 2026, one-fm and contributors
"""The delegate_step tool of ProsAlly: its script, and the patch that puts it on the map."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a.guardrails import DelegationRefused
from processa.patches.v1_0.add_prosally_delegate_step_tool import (
	ADHOC_ID,
	SCRIPT,
	SHAPE_ID,
	with_shape,
)

COMPLETION = '<bpmn:completionCondition xsi:type="bpmn:tFormalExpression">True</bpmn:completionCondition>'
MAP = f"""<bpmn:definitions>
  <bpmn:process id="p">
    <bpmn:adHocSubProcess id="{ADHOC_ID}">
      <bpmn:scriptTask id="read_process_map" name="read_process_map"></bpmn:scriptTask>
      {COMPLETION}
    </bpmn:adHocSubProcess>
    <bpmn:adHocSubProcess id="prosally_libraries">
      <bpmn:scriptTask id="lib_ir" name="Lib IR"></bpmn:scriptTask>
      {COMPLETION}
    </bpmn:adHocSubProcess>
  </bpmn:process>
  <bpmndi:BPMNDiagram><bpmndi:BPMNPlane id="plane">
  </bpmndi:BPMNPlane></bpmndi:BPMNDiagram>
</bpmn:definitions>"""
CONTEXT = {"element_id": "Task_1", "element_name": "Check the request"}


def run_tool(task_data: dict, delegate=None, context=None, map_name: str = "My Map") -> dict:
	"""Run the tool script the way the engine does: separate globals and locals, with its inputs as names."""
	result = {}
	scope = {
		"frappe": frappe,
		"result": result,
		"task_data": task_data,
		"context_docname": "CONV-1",
		"import_script": lambda name: SimpleNamespace(prosally_config=lambda: {"agent_id": "prosally_agent"}),
	}
	context_patch = (
		{"side_effect": context} if isinstance(context, Exception) else {"return_value": context or CONTEXT}
	)
	with (
		patch(
			"processa.processa_engine.agent_runtime.turn_state.get_turn", return_value={"diagram_name": map_name}
		),
		patch(
			"processa.ai_agent_registry.definitions.prosally.helpers_step_context.build_step_context", **context_patch
		),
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


class TestDelegateStepShape(FrappeTestCase):
	def test_the_shape_goes_into_the_tools_sub_process_only(self):
		xml = with_shape(MAP)
		tools = xml[xml.index(f'id="{ADHOC_ID}"') : xml.index('id="prosally_libraries"')]
		libraries = xml[xml.index('id="prosally_libraries"') : xml.index("<bpmndi:")]
		self.assertIn(f'<bpmn:scriptTask id="{SHAPE_ID}"', tools)
		self.assertNotIn(f'id="{SHAPE_ID}"', libraries)

	def test_the_shape_carries_its_arguments_and_one_diagram_box(self):
		xml = with_shape(MAP)
		self.assertIn("aiToolParams=", xml)
		self.assertIn("Docu Agent", xml)
		self.assertEqual(xml.count(f'bpmnElement="{SHAPE_ID}"'), 1)

	def test_applying_it_twice_changes_nothing(self):
		once = with_shape(MAP)
		self.assertEqual(with_shape(once), once)

	def test_a_stale_shape_is_replaced_not_duplicated(self):
		stale = with_shape(MAP).replace("Hands one step", "Old words for one step")
		fresh = with_shape(stale)
		self.assertEqual(fresh.count(f'<bpmn:scriptTask id="{SHAPE_ID}"'), 1)
		self.assertNotIn("Old words", fresh)

	def test_a_map_without_the_tools_sub_process_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			with_shape("<bpmn:definitions></bpmn:definitions>")
