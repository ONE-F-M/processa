# Copyright (c) 2026, one-fm and contributors
"""Cards a delegated step proposes in the ProsAlly chat: step id, saved state, correction and field changes."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.a2a.execute import proposals_in
from processa.api.prosally_cards import (
	apply_field_changes,
	correct_card,
	default_placement,
	set_delegated_card_state,
)
from processa.api.prosally_chat import work_entries
from processa.tests.test_prosally_chat import USER_A, USER_B, make_chat, make_task, make_user

STEP = {"element_id": "Task_1", "element_name": "Check the request"}
SCRIPT = {"name": "onefm.script_diff", "value": {"mode": "CREATE", "modified_script": "x = 1", "step_id": "Task_1"}}
FORM = {"name": "onefm.doctype_schema", "value": {"doctype_ir": {"name": "Leave"}, "step_id": "Task_1"}}


class TestProsAllyCards(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		make_user(USER_A)
		make_user(USER_B)
		self.chat = make_chat(USER_A, diagram="ZzCards Diagram", process="ZzCards Process")
		self.addCleanup(self.remove_data)
		self.agent_configuration = frappe.db.get_value("AI Agent Configuration", {"agent_id": "logix_agent"}, "name")
		self.task = make_task(
			self.chat,
			state="completed",
			agent_configuration=self.agent_configuration,
			request_payload=json.dumps(
				{"instruction": "Write it", "context": STEP, "parent_conversation": self.chat}
			),
			result=json.dumps({"text": "Here", "proposals": [SCRIPT, FORM, SCRIPT]}),
		)

	def remove_data(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Chat Message", {"conversation": self.chat})
		frappe.delete_doc("A2A Task", self.task.name, force=True, ignore_permissions=True)  # test fixture
		frappe.db.delete("Chat Conversation", {"name": self.chat})
		frappe.db.commit()

	def entry(self):
		return work_entries([self.chat], "2020-01-01 00:00:00")[0]

	def test_a_proposal_carries_the_id_of_its_step(self):
		reply = {"intent": "CREATE", "modified_script": "x = 1"}
		cards = proposals_in(reply, STEP)
		self.assertEqual(cards[0]["value"]["step_id"], "Task_1")

	def test_a_field_change_reply_becomes_a_card(self):
		reply = {"doctype": "Employee", "field_changes": [{"fieldname": "grade", "property": "reqd", "value": 1}]}
		card = proposals_in(reply, STEP)[0]
		self.assertEqual(card["name"], "onefm.field_changes")
		self.assertEqual(card["value"]["step_id"], "Task_1")

	def test_history_lists_each_card_with_its_place_among_cards_of_its_name(self):
		cards = self.entry()["proposals"]
		self.assertEqual(
			[(c["name"], c["ordinal"]) for c in cards],
			[("onefm.script_diff", 0), ("onefm.doctype_schema", 0), ("onefm.script_diff", 1)],
		)

	def test_a_saved_state_comes_back_on_that_card_only(self):
		frappe.set_user(USER_A)
		set_delegated_card_state(self.task.name, "onefm.script_diff", 1, "reject")
		cards = self.entry()["proposals"]
		self.assertEqual([c["state"] for c in cards], ["", "", "reject"])

	def test_another_user_cannot_save_a_state(self):
		frappe.set_user(USER_B)
		with self.assertRaises(frappe.PermissionError):
			set_delegated_card_state(self.task.name, "onefm.script_diff", 0, "reject")

	def test_an_unknown_action_is_refused(self):
		frappe.set_user(USER_A)
		with self.assertRaises(frappe.ValidationError):
			set_delegated_card_state(self.task.name, "onefm.script_diff", 0, "<b>")

	def test_a_correction_goes_to_the_agent_of_that_step_and_replaces_the_card(self):
		if not self.agent_configuration:
			self.skipTest("no Logix agent on this site")
		frappe.set_user(USER_A)
		with patch("processa.api.prosally_cards.delegate_step") as delegate:
			delegate.return_value.name = "A2A-NEW"
			out = correct_card(self.task.name, "onefm.script_diff", 0, " use the manager ", "Script change")
		self.assertEqual(out, {"task": "A2A-NEW"})
		parent, agent, step, brief = delegate.call_args.args[:4]
		self.assertEqual((parent, agent, step, brief), (self.chat, "logix_agent", STEP, "use the manager"))
		prosally = frappe.db.get_value("AI Agent Configuration", {"agent_id": "prosally_agent"}, "name")
		self.assertEqual(delegate.call_args.args[5], prosally)
		self.assertEqual(self.entry()["proposals"][0]["state"], "correct")
		texts = frappe.get_all("Chat Message", filters={"conversation": self.chat}, pluck="text")
		self.assertIn("Script change: use the manager", texts)

	def test_a_correction_that_cannot_be_delegated_leaves_the_chat_and_the_card_alone(self):
		if not self.agent_configuration:
			self.skipTest("no Logix agent on this site")
		frappe.set_user(USER_A)
		with patch("processa.api.prosally_cards.delegate_step", side_effect=frappe.ValidationError("refused")):
			with self.assertRaises(frappe.ValidationError):
				correct_card(self.task.name, "onefm.script_diff", 0, "use the manager", "Script change")
		self.assertEqual(self.entry()["proposals"][0]["state"], "")
		texts = frappe.get_all("Chat Message", filters={"conversation": self.chat}, pluck="text")
		self.assertNotIn("Script change: use the manager", texts)

	def test_a_correction_needs_text(self):
		frappe.set_user(USER_A)
		with self.assertRaises(frappe.ValidationError):
			correct_card(self.task.name, "onefm.script_diff", 0, "  ")

	def test_another_user_cannot_correct(self):
		frappe.set_user(USER_B)
		with self.assertRaises(frappe.PermissionError):
			correct_card(self.task.name, "onefm.script_diff", 0, "change it")

	def test_field_changes_are_refused_without_write_on_the_doctype(self):
		frappe.set_user(USER_B)
		changes = json.dumps([{"fieldname": "grade", "property": "reqd", "value": 1}])
		with patch("processa.api.prosally_cards.apply_field_properties") as apply:
			with self.assertRaises(frappe.PermissionError):
				apply_field_changes("Employee", changes)
		apply.assert_not_called()

	def test_a_new_form_defaults_to_the_app_and_module_of_a_doctype_the_process_uses(self):
		module = frappe.db.get_value("DocType", "ToDo", "module")
		app = frappe.db.get_value("Module Def", module, "app_name")
		out = default_placement(json.dumps(["No Such DocType", "ToDo"]))
		self.assertEqual(out, {"app": app, "module": module})

	def test_a_process_using_no_doctype_gives_no_default(self):
		self.assertEqual(default_placement("[]"), {"app": "", "module": ""})

	def test_field_changes_apply_when_the_person_may_write(self):
		changes = [{"fieldname": "grade", "property": "reqd", "value": 1}]
		with patch("processa.api.prosally_cards.apply_field_properties", return_value=["done"]) as apply:
			self.assertEqual(apply_field_changes("Employee", json.dumps(changes)), ["done"])
		apply.assert_called_once_with("Employee", changes)
