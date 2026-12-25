# Copyright (c) 2026, one-fm and contributors
"""Questions about which maps call or link to this one take the route that reads saved maps."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_asks_to_save_for_other_maps as patch
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits


def asks_for_links_review(text: str) -> bool:
	namespace = {}
	source = with_edits((DATA / "prosally_lib_replies.py").read_text(), patch.REPLIES_EDITS)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(source, namespace)
	return namespace["asks_for_links_review"](text)


class TestOtherMapQuestions(FrappeTestCase):
	def test_call_and_link_questions_read_the_saved_maps(self):
		self.assertTrue(asks_for_links_review("Which other process maps does this one link to?"))
		self.assertTrue(asks_for_links_review("Which saved process maps call this one?"))

	def test_a_request_to_draw_is_not_a_question_about_links(self):
		self.assertFalse(asks_for_links_review("Please add a step that calls the other process map."))
