# Copyright (c) 2026, one-fm and contributors
"""A review that is due reads the record again: a withdrawn or already held record is not reviewed."""

from unittest.mock import patch as mock_patch

import frappe
from frappe.tests.utils import FrappeTestCase
from lxml import etree

from processa.ai_agent_security.code_checks.script_validator import deep_inspect_script
from processa.patches.v1_0 import feedback_map_checks_the_record_when_the_review_is_due as patch

XML = f"""<bpmn:definitions xmlns:bpmn="{patch.BPMN}" xmlns:spiffworkflow="{patch.SPIFF}"
 xmlns:bpmndi="{patch.DI}" xmlns:dc="{patch.DC}" xmlns:di="{patch.WAYPOINT}" id="d">
 <bpmn:process id="p">
  <bpmn:intermediateCatchEvent id="wait_review"><bpmn:outgoing>f14</bpmn:outgoing></bpmn:intermediateCatchEvent>
  <bpmn:serviceTask id="ai_review"><bpmn:incoming>f14</bpmn:incoming></bpmn:serviceTask>
  <bpmn:sequenceFlow id="f14" sourceRef="wait_review" targetRef="ai_review"/>
 </bpmn:process>
 <bpmndi:BPMNDiagram id="dg"><bpmndi:BPMNPlane id="pl" bpmnElement="p"/></bpmndi:BPMNDiagram>
</bpmn:definitions>"""


def due(rating, resolution="", older=None, status="New"):
	scope = {"frappe": frappe, "doc": frappe._dict(name="FB"), "result": {}}
	row = frappe._dict(rating=rating, resolution_details=resolution, status=status)
	with mock_patch.object(frappe.db, "get_value", return_value=row):
		with mock_patch.object(frappe.db, "exists", return_value=older):
			exec(patch.SOURCE, scope)  # nosemgrep
	return scope["result"]["due"]


class TestFeedbackMapChecksTheRecordWhenTheReviewIsDue(FrappeTestCase):
	def test_only_a_negative_record_nothing_else_holds_is_reviewed(self):
		self.assertEqual(due("Negative"), "yes")
		self.assertEqual(due("Positive"), "withdrawn")
		self.assertEqual(due("Negative", resolution="Work Item: WI-1"), "reviewed")
		self.assertEqual(due("Negative", older="PI-1"), "reviewed")
		self.assertEqual(due("Negative", status="Reviewed"), "reviewed")

	def test_the_check_sits_between_the_wait_and_the_review(self):
		root = etree.fromstring(patch.rewrite(XML).encode())
		flows = {f.get("id"): f for f in root.iter(f"{{{patch.BPMN}}}sequenceFlow")}
		self.assertEqual(flows["f14"].get("targetRef"), "check_due")
		self.assertEqual(flows["f_due_review"].get("targetRef"), "ai_review")
		self.assertEqual(flows["f_due_withdrawn"].get("targetRef"), "wait_review")
		self.assertEqual(flows["f_due_reviewed"].get("targetRef"), "end_already_reviewed")

	def test_the_script_passes_the_save_checks(self):
		self.assertEqual(deep_inspect_script(patch.SOURCE), [])

	def test_a_map_without_that_path_is_left_alone(self):
		self.assertIsNone(patch.rewrite(XML.replace('id="ai_review"', 'id="other"')))
