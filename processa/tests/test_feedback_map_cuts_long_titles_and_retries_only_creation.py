# Copyright (c) 2026, one-fm and contributors
"""A long Work Item title is cut with the full one kept, and a failed creation is retried without a review."""

import json
from html import escape

import frappe
from frappe.tests.utils import FrappeTestCase
from lxml import etree

from processa.patches.v1_0 import feedback_map_cuts_long_titles_and_retries_only_creation as patch

PARAMS = escape(json.dumps({"title": "old", "description": "<p>body</p>"}), quote=True)
XML = f"""<bpmn:definitions xmlns:bpmn="{patch.BPMN}" xmlns:spiffworkflow="{patch.SPIFF}"
 xmlns:bpmndi="{patch.DI}" xmlns:dc="{patch.DC}" xmlns:di="{patch.WAYPOINT}" id="d">
 <bpmn:process id="p">
  <bpmn:serviceTask id="create_work_item" spiffworkflow:connectorParams="{PARAMS}"/>
  <bpmn:serviceTask id="find_duplicate"/>
  <bpmn:exclusiveGateway id="gw_retry"/>
  <bpmn:intermediateCatchEvent id="wait_review"><bpmn:incoming>f19</bpmn:incoming>
   <bpmn:timerEventDefinition id="t"><bpmn:timeDate>"2027-01-01T05:00:00+00:00"</bpmn:timeDate></bpmn:timerEventDefinition>
  </bpmn:intermediateCatchEvent>
  <bpmn:sequenceFlow id="f19" sourceRef="gw_retry" targetRef="wait_review"/>
 </bpmn:process>
 <bpmndi:BPMNDiagram id="dg"><bpmndi:BPMNPlane id="pl" bpmnElement="p"/></bpmndi:BPMNDiagram>
</bpmn:definitions>"""


def render(key: str, title: str) -> str:
	root = etree.fromstring(patch.rewrite(XML).encode())
	step = root.find(f".//{{{patch.BPMN}}}serviceTask[@id='create_work_item']")
	template = json.loads(step.get(f"{{{patch.SPIFF}}}connectorParams"))[key]
	data = frappe._dict(review_result=frappe._dict(new_work_item=frappe._dict(title=title)))
	return frappe.render_template(template, {"doc": frappe._dict(rated_by="Administrator"), "task_data": data})


class TestFeedbackMapCutsLongTitlesAndRetriesOnlyCreation(FrappeTestCase):
	def test_a_long_title_is_cut_and_kept_whole_in_the_description(self):
		long = "x" * 200
		self.assertEqual(len(render("title", long)), 140)
		self.assertIn(long, render("description", long))

	def test_a_short_title_adds_nothing_to_the_description(self):
		self.assertTrue(render("title", "Short").endswith("] Short"))
		self.assertEqual(render("description", "Short"), "<p>body</p>")

	def test_a_failed_creation_goes_back_to_creating_and_a_failed_review_to_reviewing(self):
		root = etree.fromstring(patch.rewrite(XML).encode())
		flows = {f.get("id"): f for f in root.iter(f"{{{patch.BPMN}}}sequenceFlow")}
		self.assertEqual(flows["f19"].get("targetRef"), "gw_retry_step")
		self.assertEqual(flows["f_retry_create"].findtext(f"{{{patch.BPMN}}}conditionExpression"), "link_only == True")
		self.assertEqual(flows["f_retry_link"].get("targetRef"), "find_duplicate")
		self.assertEqual(flows["f_retry_review"].get("targetRef"), "wait_review")

	def test_a_map_without_the_retry_step_is_left_alone(self):
		self.assertIsNone(patch.rewrite(XML.replace('id="gw_retry"', 'id="other"')))
