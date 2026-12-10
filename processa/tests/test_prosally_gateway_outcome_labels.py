# Copyright (c) 2026, one-fm and contributors
"""Only gateway outcomes carry a label, a merge gateway needs no name, and a label can be cleared."""

from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.prosally.tools_pipeline import _RULE_HINTS
from processa.ai_agent_registry.definitions.prosally.validators import validate_bpmn_xml
from processa.patches.v1_0 import prosally_labels_only_gateway_outcomes as patch
from processa.tests.library import library

GENERATOR = (
	'{ "from": "start", "to": "task_fill",       "name": "Begin" },\n'
	'{ "from": "gw", "to": "task_ok", "name": "Yes", "condition": "action == \'Approve\'" },\n'
	'{ "from": "task_ok", "to": "end", "name": "Done" }\n'
	'"name": "Optional label on the arrow",\n'
	"  ✓ No node has both multiple incoming AND multiple outgoing flows (except after normalisation)\n"
	"=== OUTPUT ==="
)
WRITER = 'Operations:\n- {"op": "rename", "id": "<id>", "name": "<new name>"}\n- {"op": "reconnect"}'

BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
DI = "http://www.omg.org/spec/BPMN/20100524/DI"


def _xml(split_name: str, merge_name: str) -> str:
	flows = [("f1", "s", "t1"), ("f2", "t1", "split"), ("f3", "split", "t2"), ("f4", "split", "t3"),
		("f5", "t2", "merge"), ("f6", "t3", "merge"), ("f7", "merge", "e")]
	tasks = "".join(f'<userTask id="{i}" name="{i}"/>' for i in ("t1", "t2", "t3"))
	sequence = "".join(
		f'<sequenceFlow id="{i}" sourceRef="{a}" targetRef="{b}"'
		+ (' name="Yes"' if i == "f3" else ' name="No"' if i == "f4" else "")
		+ (">" + '<conditionExpression xsi:type="tFormalExpression">x == 1</conditionExpression></sequenceFlow>' if i == "f3" else "/>")
		for i, a, b in flows
	)
	return (
		f'<definitions xmlns="{BPMN}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
		'<process id="p" isExecutable="false"><startEvent id="s" name="Start"/>'
		f'{tasks}<exclusiveGateway id="split" name="{split_name}" default="f4"/>'
		f'<exclusiveGateway id="merge" name="{merge_name}"/><endEvent id="e" name="End"/>{sequence}</process></definitions>'
	)


def _label_problems(xml: str) -> list[str]:
	return [v for v in validate_bpmn_xml(xml)["violations"] if v.startswith("[label-required]")]


class TestGatewayOutcomeLabels(FrappeTestCase):
	def test_prompt_drops_plain_arrow_labels_and_keeps_outcomes(self):
		text = patch.rewritten("process_generator", GENERATOR)
		self.assertNotIn('"Begin"', text)
		self.assertNotIn('"Done"', text)
		self.assertIn('"name": "Yes"', text)
		self.assertNotIn("Optional label on the arrow", text)
		self.assertIn("Label only gateway outcomes and rework loops.", text)
		self.assertIn("No gateway has exactly one incoming and one outgoing flow", text)

	def test_prompt_rewrite_runs_once(self):
		once = patch.rewritten("modifier", GENERATOR)
		self.assertEqual(patch.rewritten("modifier", once), once)
		writer = patch.rewritten("operation_writer", WRITER)
		self.assertEqual(patch.rewritten("operation_writer", writer), writer)
		self.assertIn('"name": ""}  clears the label', writer)

	def test_merge_gateway_needs_no_name_but_a_split_does(self):
		self.assertEqual(_label_problems(_xml("Approved?", "")), [])
		self.assertEqual(len(_label_problems(_xml("", ""))), 1)

	def test_hint_names_the_non_executable_exception(self):
		self.assertIn("non-executable", _RULE_HINTS["task-type"])
		self.assertIn("non-executable", library("prosally_lib_ir.py")._rule_hints()["task-type"])

	def test_rename_to_empty_clears_an_arrow_and_still_refuses_a_step(self):
		ir_library = library("prosally_lib_ir.py")
		ir = {
			"lanes": [],
			"nodes": [{"id": "a", "name": "A", "type": "userTask"}, {"id": "b", "name": "B", "type": "userTask"}],
			"flows": [{"id": "f1", "from": "a", "to": "b", "name": "Submitted"}],
		}
		cleared, why = ir_library.apply_operations(ir, [{"op": "rename", "id": "f1", "name": ""}])
		self.assertEqual(why, "")
		self.assertEqual(cleared["flows"][0]["name"], "")
		self.assertEqual((len(cleared["nodes"]), len(cleared["flows"])), (2, 1))
		refused, why = ir_library.apply_operations(ir, [{"op": "rename", "id": "a", "name": ""}])
		self.assertIsNone(refused)
		self.assertIn("empty", why)
