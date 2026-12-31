# Copyright (c) 2026, one-fm and contributors
"""A change that leaves a decision unroutable says so first, and saves no masked assignee."""

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_reports_routing_problems_first as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

HEAD = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"><bpmn:process id="p">'
	'<bpmn:startEvent id="s"/><bpmn:userTask id="triage" name="Triage"/>'
	'<bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="triage"/>'
)
TAIL = "</bpmn:process></bpmn:definitions>"
BEFORE = HEAD + '<bpmn:endEvent id="e"/><bpmn:sequenceFlow id="f2" sourceRef="triage" targetRef="e"/>' + TAIL


def condition(flow: str, source: str, target: str, text: str) -> str:
	return (
		f'<bpmn:sequenceFlow id="{flow}" sourceRef="{source}" targetRef="{target}">'
		f"<bpmn:conditionExpression>{text}</bpmn:conditionExpression></bpmn:sequenceFlow>"
	)


AFTER = (
	HEAD
	+ '<bpmn:exclusiveGateway id="g" name="Outcome?"/><bpmn:endEvent id="e"/>'
	+ '<bpmn:userTask id="reply" name="Employee replies" spiffworkflow:assigneeUser="[EMAIL_1]"/>'
	+ '<bpmn:sequenceFlow id="f2" sourceRef="triage" targetRef="g"/>'
	+ condition("f3", "g", "reply", 'triage_outcome == "ask"')
	+ condition("f4", "g", "e", 'triage_outcome == "close"')
	+ '<bpmn:sequenceFlow id="f5" sourceRef="reply" targetRef="g"/>'
	+ TAIL
)


class TestProsallyReportsRoutingProblemsFirst(FrappeTestCase):
	def setUp(self):
		self.maps = import_script("ProsAlly: Lib Map XML")
		functions = (DATA / fix.FUNCTIONS).read_text()
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(functions, self.maps.__dict__)

	def test_an_unset_variable_gets_a_default_path_and_is_reported(self):
		xml, problems = self.maps.routing_check(BEFORE, AFTER)

		self.assertIn('default="f4"', xml)
		self.assertNotIn('triage_outcome == "close"', xml)
		self.assertIn("triage_outcome", " ".join(problems))

	def test_a_masked_assignee_is_not_saved_and_a_bare_loop_is_reported(self):
		xml, problems = self.maps.routing_check(BEFORE, AFTER)

		self.assertNotIn("[EMAIL_1]", xml)
		self.assertIn("[EMAIL_1]", problems[0])
		self.assertIn("returns straight to Outcome?", problems[-1])

	def test_a_new_step_with_nobody_assigned_is_reported(self):
		_xml, problems = self.maps.routing_check(BEFORE, AFTER)

		self.assertIn("Nobody is assigned to these new steps: Employee replies", " ".join(problems))

	def test_a_loop_through_a_join_back_to_the_deciding_step_is_not_reported(self):
		joined = HEAD + '<bpmn:exclusiveGateway id="j"/><bpmn:userTask id="more" name="More"/>'
		joined += '<bpmn:exclusiveGateway id="g" name="Outcome?"/><bpmn:endEvent id="e"/>'
		for flow, source, target in (
			("a", "triage", "j"),
			("b", "j", "g"),
			("c", "g", "more"),
			("d", "g", "e"),
		):
			joined += f'<bpmn:sequenceFlow id="{flow}" sourceRef="{source}" targetRef="{target}"/>'
		back = '<bpmn:sequenceFlow id="r" sourceRef="more" targetRef="{}"/>' + TAIL

		merge = '<bpmn:exclusiveGateway id="k"/>'
		for flow, source, target in (("m", "s", "k"), ("n", "k", "triage")):
			merge += f'<bpmn:sequenceFlow id="{flow}" sourceRef="{source}" targetRef="{target}"/>'

		_xml, problems = self.maps.routing_check(BEFORE, joined + merge + back.format("k"))
		self.assertNotIn("returns straight", " ".join(problems))
		_xml, problems = self.maps.routing_check(BEFORE, joined + back.format("j"))
		self.assertIn("More returns straight to Outcome?", " ".join(problems))

	def test_an_unchanged_map_has_nothing_open(self):
		self.assertEqual(self.maps.routing_check(BEFORE, BEFORE), (BEFORE, []))

	def test_the_reply_leads_with_the_problems_and_claims_nothing_kept(self):
		replies = import_script("ProsAlly: Lib Replies")
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(fix.REPLY, replies.__dict__)
		reply = "Done. All existing configurations have been preserved.\n\nThese decisions need your attention:\n- x"

		text = replies.with_open_problems(reply, ["Outcome?: not set"])

		self.assertTrue(text.startswith("The change is made, but"))
		self.assertNotIn("preserved", text)
		self.assertNotIn("need your attention", text)
