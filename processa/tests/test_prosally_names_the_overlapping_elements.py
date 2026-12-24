# Copyright (c) 2026, one-fm and contributors
"""An overlap question is answered from the diagram positions, without a model call."""

from types import ModuleType
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_names_the_overlapping_elements import EDITS
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

library = ModuleType("prosally_lib_stage_replies")
library.frappe = frappe
# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
exec(with_edits((DATA / "prosally_lib_stage_replies.py").read_text(), EDITS), library.__dict__)

FLAGGED = [{"id": "task_book", "rule": "bpmnlint/no-overlapping-elements"}]


def diagram(second_x: int) -> str:
	"""Two tasks, the second drawn at second_x."""
	shapes = "".join(
		f'<bpmndi:BPMNShape bpmnElement="{i}"><dc:Bounds x="{x}" y="0" width="100" height="80"/></bpmndi:BPMNShape>'
		for i, x in (("task_book", 0), ("task_notify", second_x))
	)
	return (
		'<definitions xmlns="urn:model" xmlns:bpmndi="urn:di" xmlns:dc="urn:dc"><process>'
		'<task id="task_book" name="Book Shift"/><task id="task_notify" name="Notify Employee"/>'
		f"</process>{shapes}</definitions>"
	)


class TestOverlapDiagnosis(FrappeTestCase):
	def _reply(self, xml: str, text: str, findings: list) -> str:
		with patch.object(library, "confirmation_reply", return_value=False):
			return library.diagnose_output(xml, [text], findings)["response"]

	def test_the_reply_names_both_shapes_and_which_to_move(self):
		reply = self._reply(diagram(50), "Why does task_book overlap another element?", FLAGGED)
		self.assertIn('"Book Shift" overlaps "Notify Employee". Move "Book Shift"', reply)

	def test_a_finding_that_no_longer_holds_is_said_to_be_gone(self):
		reply = self._reply(diagram(300), "Why does this element overlap?", FLAGGED)
		self.assertIn('"Book Shift" does not overlap another element', reply)

	def test_a_runtime_error_that_mentions_overlap_is_left_to_the_diagnosis(self):
		error = "OverlapError in Book Shift: the employee has an overlapping shift"
		self.assertIsNone(library.overlap_reply(diagram(50), error, []))
