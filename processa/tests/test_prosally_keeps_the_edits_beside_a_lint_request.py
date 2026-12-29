# Copyright (c) 2026, one-fm and contributors
"""A mixed lint request keeps its edits, and the confirmation names the warnings that need a person."""

from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_keeps_the_edits_beside_a_lint_request as patch
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_reads_a_brief_as_a_brief import CONTEXT_EDITS as BRIEF_EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

# The function as the live library has it, followed by the function the patch adds its own before.
LIVE_CHECK = r'''def lint_fix_requested(texts: list) -> bool:
	"""True when the newest message that is not a yes or a no asks to fix lint findings and asks for no other change."""
	from processa.ai_agent_memory.text_clean import strip_html

	import re

	newest = next((text for text in texts if text and not confirmation_reply(text)), "")
	request = "\n".join(strip_html(line) for line in re.split(r"\n|<br\s*/?>|</(?:p|li|div)>", newest))
	sentences = re.split(r"(?<=[.!?])\s+|\n+", request)
	lint = [s for s in sentences if _lint_fix_request().search(s)]
	other = " ".join(s for s in sentences if s not in lint)
	return bool(lint) and not re.search(r"\b(?:add|create|insert|rename|replace|connect)\b", other, re.I)


def search_dms_for_turn():
	pass
'''

# The lines of the classify step the patch edits.
CLASSIFY_STEP = """if True:
    _parts = []
    lint_fix = None
    lint_none = False
    if True:
        question = "Shall I go ahead?"
        response_text = _replies.join_confirmation(summary, question)
"""


def library() -> dict:
	namespace = {"frappe": frappe}
	brief = with_edits((DATA / "prosally_lib_context.py").read_text(), BRIEF_EDITS)
	live = with_edits(LIVE_CHECK, patch.CONTEXT_EDITS)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(brief + "\n\n" + live, namespace)
	return namespace


context = library()


def confirm_question(message: str, left: list) -> str:
	scope = {
		"frappe": frappe,
		"message": message,
		"current_xml": "",
		"turn": {},
		"summary": "",
		"_ctx_lib": SimpleNamespace(lint_also_asked=context["lint_also_asked"]),
		"_xml_lib": SimpleNamespace(lint_findings=lambda *args: {"left": left}),
		"_replies": SimpleNamespace(
			quoted=lambda name: f'"{name}"', join_confirmation=lambda summary, question: question
		),
	}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(with_edits(CLASSIFY_STEP, patch.CLASSIFY_EDITS), scope)
	return scope["response_text"]


CROSSING = [{"name": "Approve to Pay", "message": "Line crosses another line."}]


class TestMixedLintRequest(FrappeTestCase):
	def test_an_edit_in_the_same_sentence_as_the_warning_is_not_a_lint_only_request(self):
		for text in (
			"Add a user task 'Notify Supervisor' after Review, and fix the warning too.",
			"Please fix the warnings and remove the second approval step",
			"Fix the errors. Change the name of the first step.",
		):
			self.assertFalse(context["lint_fix_requested"]([text]), text)
			self.assertTrue(context["lint_also_asked"](text), text)

	def test_a_request_to_fix_warnings_only_stays_lint_only(self):
		for text in (
			"Please fix the crossing edge warnings.",
			"Fix the lint errors, do not change anything else.",
			"Fix the warnings and change nothing",
		):
			self.assertTrue(context["lint_fix_requested"]([text]), text)
			self.assertFalse(context["lint_also_asked"](text), text)

	def test_the_confirmation_names_what_needs_a_person(self):
		question = confirm_question("Add a step after Review, and fix the warning too.", CROSSING)
		self.assertIn("A person needs to do it in the editor", question)
		self.assertIn('"Approve to Pay": Line crosses another line.', question)
		self.assertTrue(question.endswith("Shall I go ahead?"))

	def test_a_request_without_a_warning_gets_the_plain_question(self):
		self.assertEqual(confirm_question("Add a step after Review", CROSSING), "Shall I go ahead?")
