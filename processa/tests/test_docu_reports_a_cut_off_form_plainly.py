# Copyright (c) 2026, one-fm and contributors
"""A Docu form too big for the model's output gets room to be written, and a plain reply with a next step if it still is."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_gives_a_large_form_room_and_reports_a_cut_off_plainly as fix

RAW = (
	"The model hit its 16384-token output limit before finishing. Raise Max Tokens on the agent "
	"configuration (or the task shape) and try again."
)
# The live Finalize script around the failed-tool branch, inside the two blocks it sits in.
FINALIZE = (
	"from processa.api.server_scripts import PROVIDER_ERROR_CODES, turn_failure_text\n"
	"if True:\n"
	"    if True:\n"
	'        _error_code = _tool_error.get("error_code") or _tool_error.get("error_class") or ""\n'
	'        _reply = "refusal"\n'
	"        if _error_code in PROVIDER_ERROR_CODES:\n"
	'            _reply = "unavailable"\n'
	"        elif _tool_error:\n"
	'            _reply = turn_failure_text(_error_code, _tool_error.get("error"))\n'
)


def _reply(tool_error):
	scope = {"_tool_error": tool_error, "frappe": frappe}
	exec(fix.patched_finalize(FINALIZE), scope)
	return scope["_reply"]


class TestCutOffFormReply(FrappeTestCase):
	def test_a_tool_that_hit_the_output_limit_gets_a_short_reply_with_a_next_step(self):
		errors = ({"error": RAW, "error_class": "LLMTruncatedError"}, {"error": RAW, "error_code": "FAILED_MODEL_CALL"})
		for error in errors:
			reply = _reply(error)
			self.assertIn("This change is too big for the model to write in one go", reply)
			self.assertIn("Ask for a smaller part of it", reply)
			self.assertNotIn("Max Tokens", reply)

	def test_any_other_failure_keeps_its_own_reply(self):
		reply = _reply({"error": "slow", "error_code": "TIMEOUT"})
		self.assertIn("The model took too long", reply)
		self.assertEqual(_reply({"error": "key rejected", "error_code": "FAILED_MODEL_CALL"}), "unavailable")


class TestWriterRoom(FrappeTestCase):
	def _run(self, tokens):
		with (
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(frappe.db, "get_value", return_value=tokens),
			patch.object(frappe.db, "set_value") as set_value,
			patch.object(frappe, "get_all", return_value=[]),
		):
			fix.execute()
		return set_value

	def test_a_writer_below_the_minimum_is_raised(self):
		self.assertEqual(self._run(16384).call_args.args[1:], (fix.WRITER, "max_tokens", 32768))

	def test_a_writer_at_or_above_the_minimum_is_left_alone(self):
		self.assertFalse(self._run(32768).called)
		self.assertFalse(self._run(40000).called)

	def test_the_finalize_patch_applies_once_and_skips_a_script_missing_the_branch(self):
		finalized = fix.patched_finalize(FINALIZE)
		self.assertEqual(fix.patched_finalize(finalized), finalized)
		self.assertEqual(fix.patched_finalize("no branch"), "no branch")
