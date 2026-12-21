# Copyright (c) 2026, one-fm and contributors
"""A Docu form too big for the model's output gets room to be written, and a plain reply with a next step if it still is."""

from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.docu.helpers_failure_text import hit_output_limit, output_limit_reply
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
WRITE_SCHEMA = '    draft = run_sync(_adapter.complete(system=_system, user=prompt, tools=_writer_tools)).text or ""\n'


def _reply(tool_error):
	scope = {"_tool_error": tool_error}
	exec(fix.patched_finalize(FINALIZE), scope)
	return scope["_reply"]


class TestCutOffFormReply(FrappeTestCase):
	def test_a_tool_that_hit_the_output_limit_gets_a_short_reply_with_a_next_step(self):
		errors = ({"error": RAW, "error_class": "LLMTruncatedError"}, {"error": RAW, "error_code": "FAILED_MODEL_CALL"})
		for error in errors:
			reply = _reply(error)
			self.assertEqual(reply, output_limit_reply())
			self.assertIn("Ask for a smaller part of it", reply)
			self.assertNotIn("Max Tokens", reply)

	def test_any_other_failure_keeps_its_own_reply(self):
		reply = _reply({"error": "slow", "error_code": "TIMEOUT"})
		self.assertIn("The model took too long", reply)
		self.assertEqual(_reply({"error": "key rejected", "error_code": "FAILED_MODEL_CALL"}), "unavailable")

	def test_the_output_limit_is_recognised_by_class_or_by_message(self):
		self.assertTrue(hit_output_limit("LLMTruncatedError", ""))
		self.assertTrue(hit_output_limit("FAILED_MODEL_CALL", RAW))
		self.assertFalse(hit_output_limit("TIMEOUT", "The model took too long"))
		self.assertFalse(hit_output_limit("", None))


class TestWriteSchemaRoom(FrappeTestCase):
	def test_the_writer_call_is_given_a_larger_output_limit(self):
		self.assertIn("max_tokens=32768", fix.patched_write_schema(WRITE_SCHEMA))

	def test_the_patches_apply_once_and_skip_a_script_missing_an_anchor(self):
		finalized = fix.patched_finalize(FINALIZE)
		self.assertEqual(fix.patched_finalize(finalized), finalized)
		self.assertEqual(fix.patched_finalize("no anchors"), "no anchors")
		self.assertEqual(fix.patched_write_schema("no call"), "no call")
