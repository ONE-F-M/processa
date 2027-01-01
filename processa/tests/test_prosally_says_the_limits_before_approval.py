# Copyright (c) 2026, one-fm and contributors
"""The plan says what a diagram cannot hold, and lists only documents the request is about."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_says_the_limits_before_approval as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script


class TestProsallySaysTheLimitsBeforeApproval(FrappeTestCase):
	def setUp(self):
		self.lib = import_script("ProsAlly: Lib Replies")
		functions = (DATA / fix.FUNCTIONS).read_text()
		exec(
			functions, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

	def test_what_a_diagram_cannot_hold_is_listed_to_copy(self):
		text = self.lib._elsewhere_text({"elsewhere": ["Closing Note: make it mandatory"]})

		self.assertIn("on the diagram", text)
		self.assertIn("- Closing Note: make it mandatory", text)
		self.assertEqual(self.lib._elsewhere_text({"elsewhere": []}), "")

	def test_a_document_unrelated_to_the_request_is_left_out(self):
		documents = [{"title": "Complaint Handling"}, {"title": "Annual Leave"}]
		turn = {
			"user_text": "Yes, proceed",
			"chat_history": [{"role": "user", "content": "close the complaint"}],
		}

		self.assertEqual(self.lib._related_documents(documents, turn), documents[:1])

	def test_each_prompt_is_told_once_what_a_diagram_holds(self):
		row = frappe._dict(text='"settings": ["x"]')
		database = patch.multiple(
			frappe.db,
			get_value=lambda *a, **k: ("row", row.text),
			set_value=lambda *a: row.update(text=a[-1]),
		)

		with database:
			fix.append_rule("agent", "confirmer")
			fix.append_rule("agent", "confirmer")

		self.assertEqual(row.text.count(fix.MARKER), 1)
		self.assertIn('"elsewhere"', row.text)

	def test_a_path_between_unnamed_decisions_shows_no_internal_id(self):
		source = with_edits((DATA / "prosally_lib_replies.py").read_text(), fix.REPLY_EDITS[1:3])
		exec(
			source, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		xml = (
			'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="p">'
			'<bpmn:exclusiveGateway id="GW_Merge"/><bpmn:parallelGateway id="GW_Join"/>'
			'<bpmn:sequenceFlow id="f" sourceRef="GW_Merge" targetRef="GW_Join"/></bpmn:process></bpmn:definitions>'
		)

		reply = self.lib.describe_changes(xml, xml, [{"op": "remove", "id": "f"}])

		self.assertNotIn("GW_", reply)
