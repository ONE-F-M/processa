# Copyright (c) 2026, one-fm and contributors
"""Finalize replies with the tool Classify Intent routed to when the model skipped it."""

import ast
import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_finalize_runs_the_routed_tool as routed
from processa.processa_engine.agent_runtime.turn_state import clear_turn, get_turn, set_turn
from processa.tests.library import import_script, library

CONV = "zz-prosally-routed-tool"
GENERIC = "Could you tell me more about the process you'd like to model?"
OLD = json.loads((Path(__file__).parent / "fixtures" / "prosally_routed_scripts.json").read_text())
STAGE = library("prosally_lib_stage_replies.py")
CLASSIFY = 'result["intent"] = "INCOMPLETE"\nresult["next"] = "clarify"\n'


def run_script(script: str, turn: dict) -> dict:
	set_turn(CONV, turn)
	result = {}
	scope = {
		"frappe": frappe,
		"context_docname": CONV,
		"result": result,
		"instance": None,
		"import_script": import_script,
	}
	exec(script, scope)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	return result


def edited(task: str, script: str) -> str:
	return routed.EDITS[task][1](script)


class TestFinalizeRunsTheRoutedTool(FrappeTestCase):
	def setUp(self):
		self.addCleanup(clear_turn, CONV)
		self.finalize = edited("finalize", OLD["finalize"])

	def test_a_skipped_clarify_replies_with_the_clarifiers_question(self):
		reply = '{"question": "Which lanes?", "options": ["HR"]}'
		with patch.object(STAGE, "complete_sub_prompt", return_value=reply):
			result = run_script(
				self.finalize,
				{"user_text": "x", "routed_tool": "clarify", "intent_reason": "no lanes", "chat_history": []},
			)

		self.assertEqual(result["ran"], "clarify")
		self.assertEqual(get_turn(CONV)["output"]["response"], "Which lanes?")

	def test_a_skipped_redirect_declines_in_the_redirect_prompts_words(self):
		config = {"sub_prompts": {"redirect": {"prompt": "Only process modelling here."}}}
		with (
			patch.object(STAGE, "prosally_config", return_value=config),
			patch.object(STAGE, "dms_answer_output", return_value=None),
		):
			result = run_script(self.finalize, {"user_text": "weather?", "routed_tool": "redirect"})

		self.assertEqual(result["ran"], "redirect")
		self.assertEqual(get_turn(CONV)["output"]["response"], "Only process modelling here.")
		self.assertEqual(get_turn(CONV)["output"]["intent"], "IRRELEVANT")

	def test_a_turn_the_routed_tool_answered_is_left_alone(self):
		output = {"intent": "CLARIFY", "action_intent": None, "response": "Which lanes?", "options": []}
		result = run_script(self.finalize, {"routed_tool": "clarify", "output": output, "done": True})

		self.assertEqual(result, {"finalized": True})
		self.assertEqual(get_turn(CONV)["output"], output)

	def test_a_turn_routed_elsewhere_keeps_the_fallback(self):
		result = run_script(self.finalize, {"routed_tool": "generate_process"})

		self.assertTrue(result["fallback"])
		self.assertNotIn("ran", result)


class TestPatchEdits(FrappeTestCase):
	def setUp(self):
		self.addCleanup(clear_turn, CONV)

	def test_every_edited_script_still_parses(self):
		for task, script in {**OLD, "classify_intent": CLASSIFY}.items():
			ast.parse(edited(task, script))

	def test_classify_records_the_routed_tool_once(self):
		self.assertEqual(edited("classify_intent", CLASSIFY).count("routed_tool"), 1)

	def test_clarify_script_runs_the_library_helper(self):
		reply = '{"question": "Who starts it?", "options": []}'
		with patch.object(STAGE, "complete_sub_prompt", return_value=reply):
			result = run_script(
				edited("clarify", OLD["clarify"]), {"user_text": "draw it", "chat_history": []}
			)

		self.assertEqual(result["response"], "Who starts it?")
		self.assertTrue(get_turn(CONV)["done"])

	def test_redirect_script_runs_the_library_helper(self):
		config = {"sub_prompts": {"redirect": {"prompt": "Only process modelling here."}}}
		with (
			patch.object(STAGE, "prosally_config", return_value=config),
			patch.object(STAGE, "dms_answer_output", return_value=None),
		):
			result = run_script(edited("redirect", OLD["redirect"]), {"user_text": "weather?"})

		self.assertEqual(result["response"], "Only process modelling here.")

	def test_clarify_without_a_model_answer_names_the_missing_piece(self):
		with patch.object(STAGE, "complete_sub_prompt", return_value="not json"):
			result = run_script(
				edited("clarify", OLD["clarify"]),
				{"user_text": "draw it", "intent_reason": "no lanes named", "chat_history": []},
			)

		self.assertNotEqual(result["response"], GENERIC)
		self.assertIn("lane", result["response"])

	def test_a_script_whose_anchor_moved_is_not_edited(self):
		self.assertIsNone(routed.finalize_runs_routed_tool("result['finalized'] = True\n"))
		self.assertIsNone(edited("clarify", "result = {}\n"))
