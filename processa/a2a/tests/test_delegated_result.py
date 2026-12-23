# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""A delegated chat turn stores its proposal with the agent and step, and the caller gets it back."""

from __future__ import annotations

from unittest.mock import patch

import frappe

from processa.a2a import client_ops, local
from processa.a2a.tests.test_a2a_local import LocalDelegationCase
from processa.a2a.tests.test_delegated_turn_context import no_map_starts

SCRIPT_REPLY = {
	"response": "Here is the script.",
	"intent": "CREATE",
	"modified_script": "result['x'] = 1",
	"suggested_name": "Set X",
	"apply_target": "Task_1",
}
FORM_REPLY = {"response": "Here is the form.", "intent": "CREATE", "doctype_ir": {"doctype_name": "Visit"}}
STEP_ONE = {"element_id": "Task_1", "element_name": "Check visit"}
STEP_TWO = {"element_id": "Task_2", "element_name": "Log visit"}


class TestDelegatedResult(LocalDelegationCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(no_map_starts())

	def delegate(self, reply, step=None):
		turn = {"response": "", "conversation": None, **reply}
		with patch("processa.api.a2a.invoke_agent", return_value=turn):
			task = local.delegate(
				self.orchestrator.name, self.worker.name, "write it", extra_payload={"context": step or {}}
			)
		task.reload()
		return task, frappe.parse_json(task.result)

	def test_a_script_proposal_is_stored_with_the_agent_and_step(self):
		_task, result = self.delegate(SCRIPT_REPLY, STEP_ONE)
		self.assertEqual(result["agent"], self.worker.agent_id)
		self.assertEqual(result["step"], STEP_ONE)
		self.assertEqual([p["name"] for p in result["proposals"]], ["onefm.script_diff"])
		proposal = result["proposals"][0]["value"]
		self.assertEqual(proposal["modified_script"], "result['x'] = 1")
		self.assertEqual(proposal["suggested_name"], "Set X")
		self.assertEqual(proposal["apply_target"], "Task_1")

	def test_a_form_proposal_is_stored_in_the_shape_of_the_editor_card(self):
		_task, result = self.delegate(FORM_REPLY, STEP_ONE)
		self.assertEqual(result["proposals"][0]["name"], "onefm.doctype_schema")
		self.assertEqual(result["proposals"][0]["value"]["doctype_ir"], {"doctype_name": "Visit"})

	def test_a_text_only_reply_stores_the_text_and_no_proposal(self):
		_task, result = self.delegate({"response": "Which form do you mean?", "intent": "DISAMBIGUATE"}, STEP_ONE)
		self.assertEqual(result["text"], "Which form do you mean?")
		self.assertEqual(result["proposals"], [])

	def test_two_steps_keep_their_own_step_ids(self):
		_task, first = self.delegate(SCRIPT_REPLY, STEP_ONE)
		_task, second = self.delegate(FORM_REPLY, STEP_TWO)
		self.assertEqual(first["step"]["element_id"], "Task_1")
		self.assertEqual(second["step"]["element_id"], "Task_2")

	def test_the_caller_gets_the_agent_step_and_proposals_back(self):
		turn = {"response": "ok", "conversation": None, **SCRIPT_REPLY}
		params = self.params()
		with patch("processa.api.a2a.invoke_agent", return_value=turn):
			answer = client_ops.delegate_to_local_agent(params, self.ctx())
		self.assertEqual(answer["state"], "completed")
		self.assertEqual(answer["agent"], self.worker.agent_id)
		self.assertEqual(answer["proposals"][0]["name"], "onefm.script_diff")

	def test_a_failed_turn_has_no_proposal(self):
		with patch("processa.api.a2a.invoke_agent", side_effect=RuntimeError("model down")):
			answer = client_ops.delegate_to_local_agent(self.params(), self.ctx())
		self.assertEqual(answer["state"], "failed")
		self.assertNotIn("proposals", answer)

	def test_a_refused_delegation_has_no_proposal(self):
		answer = client_ops.delegate_to_local_agent(self.params(agent="no_such_agent"), self.ctx())
		self.assertEqual(answer["state"], "refused")
		self.assertNotIn("proposals", answer)
