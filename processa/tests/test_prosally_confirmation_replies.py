# Copyright (c) 2026, one-fm and contributors
"""A typed yes confirms, a typed no goes to clarify, and an instruction not to ask skips the question."""

from processa.tests.library import library
import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.prosally import helpers
from processa.processa_engine.agent_runtime.turn_state import clear_turn, get_turn, set_turn
from processa.patches.v1_0 import prosally_classifier_skip_confirmation as classifier_patch

CLASSIFY_API_METHOD = "prosally_tool_classify_intent"
CONVERSATION = "_test_prosally_confirmation"


class TestConfirmationReply(FrappeTestCase):
	def test_affirmations_and_the_approve_button(self):
		for text in ("yes", "Yes, proceed", "ok go ahead!", "Go ahead please", "<p>Sure</p>", "That's right"):
			self.assertEqual(library("prosally_lib_context.py").confirmation_reply(text), "yes", text)

	def test_declines_and_the_adjust_button(self):
		for text in ("No, let me adjust", "no", "Wait", "change the second lane", "not yet", "Don't"):
			self.assertEqual(library("prosally_lib_context.py").confirmation_reply(text), "no", text)

	def test_a_reply_that_adds_detail_is_neither(self):
		for text in ("yes but add an HR lane", "draw a leave process", "", "nothing"):
			self.assertEqual(library("prosally_lib_context.py").confirmation_reply(text), "", text)


class TestAnswerToConfirmation(FrappeTestCase):
	def _answer(self, metadata, text):
		rows = [frappe._dict(metadata=json.dumps(metadata))] if metadata is not None else []
		with patch.object(frappe, "get_all", return_value=rows):
			return library("prosally_lib_stage_replies.py").answer_to_confirmation(CONVERSATION, text)

	def test_yes_to_a_confirmation_confirms_its_action(self):
		meta = {"intent": "CONFIRM", "agent_result": {"action_intent": "MODIFY_EXISTING"}}
		self.assertEqual(self._answer(meta, "yes"), {"confirmed_action": "MODIFY_EXISTING"})
		self.assertEqual(self._answer(meta, "no, wait"), {"declined_action": "MODIFY_EXISTING"})

	def test_yes_after_anything_but_a_confirmation_is_left_to_the_classifier(self):
		self.assertEqual(self._answer({"intent": "CLARIFY", "agent_result": {}}, "yes"), {})
		self.assertEqual(self._answer(None, "yes"), {})


class TestNothingToConfirm(FrappeTestCase):
	def _reply(self, last_bot, text, process_name="Penalty Lifecycle"):
		rows = [frappe._dict(metadata=json.dumps(last_bot))] if last_bot is not None else []
		with patch.object(frappe, "get_all", return_value=rows):
			return library("prosally_lib_stage_replies.py").nothing_to_confirm_output(
				CONVERSATION, text, process_name
			)

	def test_yes_after_a_drawn_diagram_says_it_is_already_there(self):
		out = self._reply({"intent": "BPMN_GENERATED", "agent_result": {}}, "Yes, proceed")
		self.assertEqual(out["intent"], "CLARIFY")
		self.assertEqual(out["options"], [])
		self.assertIn('already on the "Penalty Lifecycle" diagram', out["response"])

	def test_yes_after_a_question_says_nothing_is_waiting(self):
		out = self._reply({"intent": "CLARIFY", "agent_result": {}}, "yes")
		self.assertIn("Nothing is waiting for a yes", out["response"])
		self.assertIn('"Penalty Lifecycle"', out["response"])

	def test_a_yes_to_a_real_confirmation_or_another_message_is_left_alone(self):
		confirm = {"intent": "CONFIRM", "agent_result": {"action_intent": "OVERWRITE_EXISTING"}}
		self.assertIsNone(self._reply(confirm, "Yes, proceed"))
		self.assertIsNone(self._reply({"intent": "BPMN_GENERATED"}, "add an approval step"))


class TestScopedOptions(FrappeTestCase):
	def _scoped(self, options, turn):
		with patch.object(
			frappe, "get_all", return_value=["Initiate Penalty", "Expense Claim", "Residency Lifecycle"]
		):
			return library("prosally_lib_stage_replies.py").scoped_options(options, turn)

	def test_another_process_on_the_site_is_not_offered(self):
		turn = {"process_name": "Initiate Penalty", "current_xml": ""}
		self.assertEqual(self._scoped(["Initiate Penalty", "Expense Claim"], turn), ["Initiate Penalty"])

	def test_a_name_on_the_open_diagram_and_free_answers_stay(self):
		xml = '<bpmn:subProcess id="s1" name="Residency Lifecycle"/>'
		turn = {"process_name": "Initiate Penalty", "current_xml": xml}
		self.assertEqual(
			self._scoped(["Residency Lifecycle", "A person raises a request"], turn),
			["Residency Lifecycle", "A person raises a request"],
		)


class TestClassifyAnswersAnUnaskedYes(FrappeTestCase):
	"""Runs the live Classify Intent Server Script with its libraries; the script reaches a site by export."""

	def setUp(self):
		self.script = frappe.db.get_value("Server Script", {"api_method": CLASSIFY_API_METHOD}, "script")
		if "nothing_to_confirm_output" not in (self.script or ""):
			self.skipTest("this site's Classify Intent script does not answer an unasked yes")
		self.conversation = frappe.get_doc(
			{"doctype": "Chat Conversation", "title": "unasked yes", "agent_mode": "ProsAlly"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Chat Message",
				"conversation": self.conversation.name,
				"message_type": "Bot",
				"text": "I've generated the Penalty Lifecycle process model.",
				"metadata": json.dumps({"intent": "BPMN_GENERATED", "agent_result": {}}),
			}
		).insert()

	def tearDown(self):
		clear_turn(self.conversation.name)

	def test_yes_with_nothing_pending_needs_no_model_and_offers_no_processes(self):
		from processa.tests.library import import_script, patch_libraries

		set_turn(
			self.conversation.name,
			{"user_text": "Yes, proceed", "process_name": "Penalty Lifecycle", "current_xml": ""},
		)
		result = {}
		patches = patch_libraries("complete_sub_prompt", lambda *a, **k: self.fail("the model was called"))
		for p in patches:
			p.start()
		self.addCleanup(lambda: [p.stop() for p in patches])
		exec(
			self.script,
			{
				"frappe": frappe,
				"context_docname": self.conversation.name,
				"result": result,
				"import_script": import_script,
			},
		)

		output = get_turn(self.conversation.name)["output"]
		self.assertEqual(result["next"], "finalize")
		self.assertEqual(output["options"], [])
		self.assertIn('already on the "Penalty Lifecycle" diagram', output["response"])


class TestClassifyScript(FrappeTestCase):
	"""Runs the live Classify Intent Server Script; the script reaches a site with the ProsAlly map by export."""

	def setUp(self):
		self.script = frappe.db.get_value("Server Script", {"api_method": CLASSIFY_API_METHOD}, "script")
		if not self.script:
			self.skipTest("the ProsAlly Classify Intent script is not on this site")

	def tearDown(self):
		clear_turn(CONVERSATION)

	def _classify(self, turn, model_reply=""):
		set_turn(CONVERSATION, {"user_text": "x", "process_name": "Leave", "current_xml": "", **turn})
		result = {}
		with patch.object(helpers, "complete_sub_prompt", return_value=model_reply) as model:
			exec(self.script, {"frappe": frappe, "context_docname": CONVERSATION, "result": result})
		return result, model

	def test_a_typed_yes_draws_without_a_model_call(self):
		result, model = self._classify({"confirmed_action": "GENERATE_NEW"})
		self.assertEqual(result["next"], "generate_process")
		model.assert_not_called()

	def test_a_typed_no_goes_to_clarify(self):
		result, model = self._classify({"declined_action": "GENERATE_NEW"})
		self.assertEqual(result["next"], "clarify")
		self.assertTrue(get_turn(CONVERSATION)["intent_reason"])
		model.assert_not_called()

	def test_skip_confirmation_draws_straight_away(self):
		reply = {"intent": "MODIFY_EXISTING", "reason": "r", "summary": "s", "question": "q?"}
		result, _ = self._classify({}, json.dumps({**reply, "skip_confirmation": True}))
		self.assertEqual(result["next"], "modify_process")
		self.assertTrue(get_turn(CONVERSATION)["confirmed"])
		result, _ = self._classify({}, json.dumps({**reply, "skip_confirmation": False}))
		self.assertEqual(result["next"], "finalize")
		self.assertEqual(get_turn(CONVERSATION)["output"]["intent"], "CONFIRM")


class TestClassifierPatch(FrappeTestCase):
	def test_the_rule_and_the_field_are_added_once(self):
		text = "Rules:\n" + classifier_patch.RULE_ANCHOR + "Respond:\n{" + classifier_patch.SHAPE_OLD
		row = frappe._dict(sub_agent_id="intent_classifier", prompt_text=text)
		doc = frappe._dict(sub_prompts=[row])
		doc.save = lambda **kwargs: None
		with (
			patch.object(frappe.db, "get_value", return_value="prosally"),
			patch.object(frappe, "get_doc", return_value=doc),
		):
			classifier_patch.execute()
			classifier_patch.execute()
		self.assertEqual(row.prompt_text.count(classifier_patch.RULE), 1)
		self.assertIn(classifier_patch.SHAPE_NEW, row.prompt_text)
		self.assertNotIn(classifier_patch.SHAPE_OLD, row.prompt_text)
