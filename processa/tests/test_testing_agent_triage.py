"""The Testing Agent labels each criterion first and only goes on with the testable ones. Plain unittest: no site."""

import re
import unittest
import xml.etree.ElementTree as ET

from processa.patches.v1_0 import testing_agent_triages_criteria_first as p
from processa.processa_connectors.operations import github as gh

# One criterion of each label.
EXAMPLES = {
	"ui": "AC1 Given the list view, When it opens, Then the page shows a button",
	"api": "AC2 The endpoint returns the rows as JSON with a status code of 200",
	"unit_test": "AC3 A test covers the grouping with sample verdicts",
	"diff_only": "AC4 The docstring names the three required fields",
	"production_only": "AC5 Payroll is correct with real payroll data in production",
	"native_device": "AC6 The push notification arrives on the Android app",
}


def triage(criteria, instruction="Instruction."):
	"""Run the stored block the way the script runs it, with a fake task_data and result."""
	task_data, result = {"criteria": criteria, "instruction": instruction}, {}
	exec(p.MEASURE_BLOCK, {"re": re, "task_data": task_data, "result": result})
	return result


class TestLabels(unittest.TestCase):
	def test_each_label_has_an_example_and_gets_it(self):
		out = triage(list(EXAMPLES.values()))
		self.assertEqual({t["id"]: t["label"] for t in out["criteria_triage"]}, {f"AC{i}": k for i, k in enumerate(EXAMPLES, 1)})

	def test_only_ui_and_api_are_testable_and_the_others_carry_their_reason(self):
		out = triage(list(EXAMPLES.values()))
		self.assertEqual(out["testable_count"], 2)
		reasons = {t["label"]: t["reason"] for t in out["criteria_triage"]}
		self.assertEqual(reasons["ui"] + reasons["api"], "")
		for label in ("unit_test", "diff_only", "production_only", "native_device"):
			self.assertTrue(reasons[label].startswith("Not tested: ") and f"({label})" in reasons[label])

	def test_a_criterion_no_rule_recognises_is_ui_so_it_is_still_tried(self):
		self.assertEqual(triage(["AC1 Something vague"])["criteria_triage"][0]["label"], "ui")

	def test_the_instruction_names_what_is_not_testable_only_when_something_is(self):
		self.assertIn("write no spec for AC3 (unit_test)", triage(list(EXAMPLES.values()))["instruction"])
		self.assertNotIn("instruction", triage([EXAMPLES["ui"], EXAMPLES["api"]]))

	def test_nothing_testable_gives_a_count_of_zero_and_no_criteria_gives_one(self):
		self.assertEqual(triage([EXAMPLES["unit_test"], EXAMPLES["diff_only"]])["testable_count"], 0)
		self.assertEqual(triage([])["testable_count"], 1)  # no list: the model numbers the criteria, as before


VERDICT = (
	"verdict = []\n_own = 0\nfor _c in _criteria:\n    _id = 'AC1'\n    _h = []\n    _states = []\n    _kind = \"\"\n"
	"    if not _h:\n        _res, _why, _is_own = \"Could not test\", \"No spec ran for this criterion.\", True\n"
	"        _kind = \"agent_failure\"\n    _entry = {\"criterion\": _c, \"result\": _res, \"reason\": _why}\n    verdict.append(_entry)\n"
)


class TestVerdict(unittest.TestCase):
	def run_verdict(self, triage_rows):
		script = p.verdict(VERDICT)
		ns = {"task_data": {"criteria_triage": triage_rows}, "_criteria": ["AC1 text"]}
		exec(script, ns)
		return ns["verdict"][0], ns["_own"]

	def test_a_not_testable_criterion_is_could_not_test_with_its_reason_and_label_and_is_not_the_runs_fault(self):
		entry, own = self.run_verdict([{"id": "AC1", "label": "unit_test", "reason": "Not tested: x (unit_test)."}])
		self.assertEqual((entry["result"], entry["reason"], entry["triage_label"]), ("Could not test", "Not tested: x (unit_test).", "unit_test"))
		self.assertEqual(own, 0)

	def test_a_testable_criterion_with_no_spec_is_still_the_runs_fault_and_carries_its_label(self):
		entry, _ = self.run_verdict([{"id": "AC1", "label": "ui", "reason": ""}])
		self.assertEqual(entry["reason"], "No spec ran for this criterion.")
		self.assertEqual(entry["triage_label"], "ui")

	def test_it_is_applied_once_and_left_alone_when_an_anchor_is_missing(self):
		self.assertIsNone(p.verdict(p.verdict(VERDICT)))
		self.assertIsNone(p.verdict("verdict = []\n"))


MAP = """<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:ns4="http://www.omg.org/spec/DD/20100524/DC" xmlns:ns5="http://www.omg.org/spec/DD/20100524/DI">
  <process id="t">
    <exclusiveGateway id="gw_tier" default="F_sonnet">
      <incoming>F3b</incoming>
      <outgoing>F_sonnet</outgoing>
      <outgoing>F_opus</outgoing>
    </exclusiveGateway>
    <sequenceFlow id="F_opus" name="Yes: Opus" sourceRef="gw_tier" targetRef="test_opus">
      <conditionExpression>review_tier == "opus"</conditionExpression>
    </sequenceFlow>
    <scriptTask id="compute_verdict">
      <incoming>F_no</incoming>
      <outgoing>F7a</outgoing>
    </scriptTask>
    <exclusiveGateway id="gw_publish" default="F_skip">
      <incoming>F_merge</incoming>
      <outgoing>F_publish</outgoing>
      <outgoing>F_skip</outgoing>
    </exclusiveGateway>
    <sequenceFlow id="F_publish" name="Yes" sourceRef="gw_publish" targetRef="upload_videos">
      <conditionExpression>publish == True</conditionExpression>
    </sequenceFlow>
    <scriptTask id="prepare_comment">
      <incoming>F_up</incoming>
      <outgoing>F_prep</outgoing>
    </scriptTask>
  </process>
  <bpmndi:BPMNDiagram><bpmndi:BPMNPlane>
      <bpmndi:BPMNEdge id="F_opus_di" bpmnElement="F_opus"><ns5:waypoint x="1" y="1"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="F_publish_di" bpmnElement="F_publish"><ns5:waypoint x="1" y="1"/></bpmndi:BPMNEdge>
  </bpmndi:BPMNPlane></bpmndi:BPMNDiagram>
</definitions>
"""
NS = {"b": "http://www.omg.org/spec/BPMN/20100524/MODEL"}


class TestMap(unittest.TestCase):
	def setUp(self):
		self.root = ET.fromstring(p.bpmn(MAP))
		self.flows = {f.get("id"): f for f in self.root.iter("{%s}sequenceFlow" % NS["b"])}

	def cond(self, flow):
		return self.flows[flow].find("b:conditionExpression", NS).text

	def test_no_testable_criterion_skips_the_model_and_the_upload(self):
		self.assertEqual((self.flows["F_no_testable"].get("sourceRef"), self.flows["F_no_testable"].get("targetRef")), ("gw_tier", "compute_verdict"))
		self.assertEqual(self.cond("F_no_testable"), "testable_count == 0")
		self.assertEqual((self.flows["F_publish_none"].get("sourceRef"), self.flows["F_publish_none"].get("targetRef")), ("gw_publish", "prepare_comment"))
		self.assertEqual(self.cond("F_publish_none"), "publish == True and testable_count == 0")

	def test_the_other_routes_only_apply_when_something_is_testable_so_exactly_one_route_matches(self):
		self.assertEqual(self.cond("F_opus"), 'review_tier == "opus" and testable_count != 0')
		self.assertEqual(self.cond("F_publish"), "publish == True and testable_count != 0")
		for count, tier, expect in ((0, "opus", ["F_no_testable"]), (0, "sonnet", ["F_no_testable"]), (3, "opus", ["F_opus"]), (3, "sonnet", [])):
			matched = [f for f in ("F_no_testable", "F_opus") if eval(self.cond(f), {"testable_count": count, "review_tier": tier})]
			self.assertEqual(matched, expect)  # no match at gw_tier falls to its default, F_sonnet

	def test_every_new_flow_is_listed_on_both_ends_and_drawn(self):
		inc = {e.get("id"): [i.text for i in e.findall("b:incoming", NS)] for e in self.root.iter() if e.find("b:incoming", NS) is not None}
		out = {e.get("id"): [i.text for i in e.findall("b:outgoing", NS)] for e in self.root.iter() if e.find("b:outgoing", NS) is not None}
		self.assertIn("F_no_testable", out["gw_tier"])
		self.assertIn("F_no_testable", inc["compute_verdict"])
		self.assertIn("F_publish_none", out["gw_publish"])
		self.assertIn("F_publish_none", inc["prepare_comment"])
		drawn = {e.get("bpmnElement") for e in self.root.iter("{http://www.omg.org/spec/BPMN/20100524/DI}BPMNEdge")}
		self.assertTrue({"F_no_testable", "F_publish_none"} <= drawn)

	def test_it_is_applied_once_and_left_alone_when_an_anchor_is_missing(self):
		self.assertIsNone(p.bpmn(p.bpmn(MAP)))
		self.assertIsNone(p.bpmn(MAP.replace("review_tier == \"opus\"", "edited")))


class TestScriptsAndPrompt(unittest.TestCase):
	def test_measure_and_comment_and_prompt_are_applied_once(self):
		measure = "x\n" + p.MEASURE_ANCHOR
		self.assertTrue(p.measure(measure).endswith(p.MEASURE_BLOCK))
		self.assertIsNone(p.measure(p.measure(measure)))
		self.assertIsNone(p.measure("no anchor"))
		comment = "y\n" + p.COMMENT_ANCHOR
		self.assertIn('"triage_label"', p.comment(comment))
		self.assertIsNone(p.comment(p.comment(comment)))
		prompt = "5c. a.\n6. Tag a test @ui when it is about what a person sees.\n"
		after = p.testing_prompt(prompt)
		self.assertIn("5d. The instruction may end with", after)
		self.assertEqual(after.replace(p.STEP, ""), prompt)
		self.assertIsNone(p.testing_prompt(after))


class TestComment(unittest.TestCase):
	def row(self, n, result, label=None):
		return {"criterion": f"AC{n} text", "result": result, "evidence": "e", **({"triage_label": label} if label else {})}

	def test_the_first_line_counts_the_testable_criteria_and_those_not_testable_here(self):
		rows = [self.row(i, "Pass", "ui") for i in range(1, 9)] + [self.row(i, "Could not test", "unit_test") for i in range(9, 13)]
		self.assertEqual(gh.render_comment("", "", rows).splitlines()[0], "Acceptance test: 8 of 8 testable criteria passed, 4 not testable here")

	def test_nothing_testable_still_has_a_first_line_and_the_reason_of_each(self):
		rows = [self.row(1, "Could not test", "diff_only")]
		rows[0]["reason"] = "Not tested: it is about the code in the diff (diff_only)."
		body = gh.render_comment("", "", rows)
		self.assertEqual(body.splitlines()[0], "Acceptance test: 0 of 0 testable criteria passed, 1 not testable here")
		self.assertIn("Not tested: it is about the code in the diff (diff_only).", body)

	def test_a_comment_without_labels_is_unchanged(self):
		self.assertEqual(gh.render_comment("", "", [self.row(1, "Pass"), self.row(2, "Fail")]).splitlines()[0], "Acceptance test: 1 of 2 criteria passed")


if __name__ == "__main__":
	unittest.main()
