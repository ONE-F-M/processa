# Copyright (c) 2026, one-fm and contributors
"""ProsAlly changes a diagram only on a yes to the change it showed, and lists each problem once."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_waits_for_a_yes as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script

CARD = {"intent": "CONFIRM", "agent_result": {"options": ["Yes, apply changes", "No, keep existing"]}}


class TestProsallyWaitsForAYes(FrappeTestCase):
	def setUp(self):
		self.stage = import_script("ProsAlly: Lib Stage Replies")
		functions = (DATA / fix.FUNCTIONS).read_text()
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(functions, self.stage.__dict__)

	def test_only_a_yes_to_the_card_approves_it(self):
		with patch.object(self.stage, "last_bot_metadata", return_value=CARD):
			for text in ("Yes, proceed", "Yes, apply changes", "ok"):
				self.assertTrue(self.stage.approves("c", text), text)
			for text in ("Change the wait to 14 days", "Yes, but use 10 days instead", "No, keep existing"):
				self.assertFalse(self.stage.approves("c", text), text)

	def test_a_request_for_the_plan_is_read_as_one(self):
		for text in ("Tell me your plan before drawing", "Let's hold that one.", "Plan first please"):
			self.assertTrue(self.stage.asks_for_plan_first(text), text)
		for text in ("Add a step 'Approve the plan'", "Change 30 days to 14 days"):
			self.assertFalse(self.stage.asks_for_plan_first(text), text)

	def test_identical_problem_lines_are_listed_once(self):
		script = """        for _p in _new_problems[:6]:
            _plain.append("- " + _text)
        output = {
            "response": str(len(_new_problems)) + " problem(s) I could not fix:\\n" + "\\n".join(_plain),
"""
		edited = with_edits(script, fix.MODIFY_EDITS)

		self.assertIn("_plain = list(dict.fromkeys(_plain))", edited)
		self.assertIn("str(len(_plain))", edited)
