"""The tested commit is recorded and shown, and a moved or unreadable PR head is handled before Pending Review."""

import json
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import record_tested_commit_and_retest_moved_head as p
from processa.tests.test_prepare_pr_comment_passes_verdict_fields import STAGING as COMMENT_SCRIPT

BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
HEAD, MOVED, CHECKED_OUT = "a" * 40, "b" * 40, "c" * 40

WORK_ITEM_COMMENT_SCRIPT = '''# Testing Agent - after post_pr_comment: comment on the Work Item and record the verdict and the run on it.
_verdict = task_data.get("verdict") or []
_wi = (task_data.get("work_item") or "").strip()
_overall = "Pass"
if _wi and frappe.db.exists("Work Item", _wi):
    _text = "<b>Testing Agent</b><br>Acceptance test."
    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)
    frappe.db.set_value("Work Item", _wi, {"test_verdict": _overall, "test_run": context_docname})
    result["work_item_commented"] = True
'''

MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn2:definitions xmlns:bpmn2="{BPMN}" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI" xmlns:ns1="http://spiffworkflow.org/bpmn/schema/1.0/core" id="D">
  <bpmn2:process id="p">
    <bpmn2:scriptTask id="Activity_TA_Brief" name="Brief">
      <bpmn2:incoming>Flow_IT_1</bpmn2:incoming>
      <bpmn2:outgoing>Flow_TA_1</bpmn2:outgoing>
    </bpmn2:scriptTask>
    <bpmn2:serviceTask id="Activity_SetInTesting" name="In Testing" />
    <bpmn2:serviceTask id="Activity_RequestReview" name="Request the review"><bpmn2:outgoing>Flow_RV_2</bpmn2:outgoing></bpmn2:serviceTask>
    <bpmn2:sequenceFlow id="Flow_IT_1" sourceRef="Activity_SetInTesting" targetRef="Activity_TA_Brief" />
    <bpmn2:sequenceFlow id="Flow_TA_1" sourceRef="Activity_TA_Brief" targetRef="Activity_RequestReview" />
    <bpmn2:sequenceFlow id="Flow_RV_2" sourceRef="Activity_RequestReview" targetRef="Activity_SetPendingReview" />
    <bpmn2:serviceTask id="Activity_SetPendingReview" name="Set to Pending Review">
      <bpmn2:incoming>Flow_RV_2</bpmn2:incoming>
      <bpmn2:outgoing>Flow_pr6</bpmn2:outgoing>
    </bpmn2:serviceTask>
  </bpmn2:process>
  <bpmndi:BPMNDiagram id="Di"><bpmndi:BPMNPlane id="Pl" bpmnElement="p">
    </bpmndi:BPMNPlane></bpmndi:BPMNDiagram>
</bpmn2:definitions>
"""


def run_script(script, task_data, **env):
	result = {}
	exec(script, {"frappe": env.pop("frappe", MagicMock()), "result": result, "task_data": task_data, **env})
	return result


def sandbox_rows(*results):
	return [SimpleNamespace(result=json.dumps(r) if r is not None else None) for r in results]


class TestTestedCommitInTheComments(unittest.TestCase):
	def prepare(self, rows):
		frappe = MagicMock()
		frappe.parse_json = json.loads
		frappe.get_all.return_value = rows
		script = p.prepare_pr_comment(COMMENT_SCRIPT)
		return run_script(script, {"verdict": [], "head_sha": HEAD}, frappe=frappe, instance=SimpleNamespace(name="i1"))

	def test_the_commit_the_sandbox_checked_out_is_the_tested_commit(self):
		out = self.prepare(sandbox_rows({"pr_head_sha": CHECKED_OUT}))
		self.assertEqual(out["tested_sha"], CHECKED_OUT)
		self.assertTrue(out["comment_summary"].startswith("Run on cccccccc."))

	def test_without_a_checkout_row_the_head_read_before_the_run_is_used(self):
		out = self.prepare([])
		self.assertEqual(out["tested_sha"], HEAD)
		self.assertTrue(out["comment_summary"].startswith("Run on aaaaaaaa."))

	def test_the_work_item_comment_shows_the_short_commit_and_the_field_gets_the_full_one(self):
		frappe = MagicMock()
		run_script(
			p.work_item_comment(WORK_ITEM_COMMENT_SCRIPT),
			{"work_item": "ITEM-1", "tested_sha": CHECKED_OUT, "verdict": []}, frappe=frappe, context_docname="A2A-1",
		)
		comment = frappe.get_doc.return_value.add_comment.call_args.args[1]
		self.assertIn("Tested commit: cccccccc", comment)
		self.assertNotIn(CHECKED_OUT, comment)
		self.assertEqual(frappe.db.set_value.call_args.args[2]["test_head_sha"], CHECKED_OUT)

	def test_each_script_is_patched_once(self):
		for change, script in ((p.prepare_pr_comment, COMMENT_SCRIPT), (p.work_item_comment, WORK_ITEM_COMMENT_SCRIPT)):
			new = change(script)
			compile(new, "script", "exec")
			self.assertIsNone(change(new))
			self.assertIsNone(change("result = {}\n"))


SET_PR_LINK_SCRIPT = """if pr_url:
    frappe.db.set_value("Work Item", context_docname, "pr_link", pr_url)
    import re

    _m = re.match(r"https?://github\\.com/([^/\\s]+)/([^/\\s]+?)(?:\\.git)?/pull/\\d+", pr_url)
"""


class TestSetPrLink(unittest.TestCase):
	def run_set(self, verdict):
		frappe = MagicMock()
		frappe.db.get_value.return_value = verdict
		run_script(p.set_pr_link(SET_PR_LINK_SCRIPT), {}, frappe=frappe, pr_url="https://github.com/ONE-F-M/one_fm/pull/9", context_docname="ITEM-1")
		return frappe

	def test_a_new_pr_link_with_no_verdict_marks_the_work_item_not_tested(self):
		frappe = self.run_set("")
		frappe.db.set_value.assert_any_call("Work Item", "ITEM-1", "test_verdict", "Not tested")

	def test_an_existing_verdict_is_kept(self):
		frappe = self.run_set("Pass")
		self.assertEqual([c.args[2] for c in frappe.db.set_value.call_args_list], ["pr_link"])

	def test_the_script_is_patched_once_and_an_unexpected_script_is_left_alone(self):
		new = p.set_pr_link(SET_PR_LINK_SCRIPT)
		compile(new, "script", "exec")
		self.assertIsNone(p.set_pr_link(new))
		self.assertIsNone(p.set_pr_link("if pr_url:\n    pass\n"))


class TestCompareTestedCommit(unittest.TestCase):
	def compare(self, head, tested, **task):
		frappe = MagicMock()
		frappe.db.get_value.return_value = tested
		task_data = {"head_pr": {"head_sha": head} if head is not None else None, **task}
		out = run_script(p.COMPARE_SCRIPT, task_data, frappe=frappe, context_docname="ITEM-1")
		return out, frappe

	def test_the_same_head_runs_no_second_test_and_keeps_the_verdict(self):
		out, frappe = self.compare(HEAD, HEAD)
		self.assertFalse(out["head_moved"])
		frappe.db.set_value.assert_not_called()

	def test_a_moved_head_sends_the_process_back_to_the_testing_agent_once(self):
		out, frappe = self.compare(MOVED, HEAD)
		self.assertEqual((out["head_moved"], out["retested"]), (True, True))
		frappe.db.set_value.assert_not_called()

	def test_a_head_that_moved_again_after_the_second_test_is_not_tested_and_does_not_loop(self):
		out, frappe = self.compare(MOVED, HEAD, retested=True)
		self.assertFalse(out["head_moved"])
		frappe.db.set_value.assert_called_once_with("Work Item", "ITEM-1", "test_verdict", "Not tested")

	def test_an_unreadable_head_sets_not_tested_with_a_comment_and_the_process_carries_on(self):
		out, frappe = self.compare(None, HEAD)
		self.assertFalse(out["head_moved"])
		frappe.db.set_value.assert_called_once_with("Work Item", "ITEM-1", "test_verdict", "Not tested")
		self.assertIn("could not be read", frappe.get_doc.return_value.add_comment.call_args.args[1])

	def test_a_work_item_with_no_tested_commit_is_not_sent_round_again(self):
		out, _ = self.compare(HEAD, "")
		self.assertFalse(out["head_moved"])

	def test_the_script_uses_no_import_so_it_needs_no_script_approval(self):
		self.assertNotIn("import ", p.COMPARE_SCRIPT)


class TestMap(unittest.TestCase):
	def setUp(self):
		self.new = p.map_xml(MAP)
		self.root = ET.fromstring(self.new.encode())

	def flows(self):
		return {f.get("id"): (f.get("sourceRef"), f.get("targetRef")) for f in self.root.iter(f"{{{BPMN}}}sequenceFlow")}

	def test_request_review_now_leads_to_the_head_comparison_and_the_gateway_chooses(self):
		flows = self.flows()
		self.assertEqual(flows["Flow_RV_2"], ("Activity_RequestReview", "Activity_CompareHead"))
		self.assertEqual(flows["Flow_HD_3"], ("Gateway_HeadMoved", "Activity_SetPendingReview"))
		self.assertEqual(flows["Flow_HD_4"], ("Gateway_HeadMoved", "Activity_TA_Brief"))
		gateway = next(self.root.iter(f"{{{BPMN}}}exclusiveGateway"))
		self.assertEqual(gateway.get("default"), "Flow_HD_3")
		moved = next(f for f in self.root.iter(f"{{{BPMN}}}sequenceFlow") if f.get("id") == "Flow_HD_4")
		self.assertEqual(moved.find(f"{{{BPMN}}}conditionExpression").text, "head_moved")

	def test_every_flow_joins_two_elements_and_the_incoming_lists_agree(self):
		ids = {e.get("id") for e in self.root.iter() if e.get("id")}
		for flow_id, (source, target) in self.flows().items():
			self.assertIn(source, ids, flow_id)
			self.assertIn(target, ids, flow_id)
		incoming = {
			e.get("id"): [i.text for i in e.findall(f"{{{BPMN}}}incoming")]
			for e in self.root.iter() if e.find(f"{{{BPMN}}}incoming") is not None
		}
		self.assertEqual(incoming["Activity_SetPendingReview"], ["Flow_HD_3"])
		self.assertIn("Flow_HD_4", incoming["Activity_TA_Brief"])

	def test_the_head_is_read_with_the_github_connector_and_a_failure_does_not_stop_the_process(self):
		node = next(e for e in self.root.iter(f"{{{BPMN}}}serviceTask") if e.get("id") == "Activity_CompareHead")
		attrs = {k.split("}")[-1]: v for k, v in node.attrib.items()}
		self.assertEqual((attrs["connectorId"], attrs["operation"], attrs["failOnError"]), ("github", "get_pull_request", "false"))
		self.assertEqual(attrs["resultVariable"], "head_pr")

	def test_the_map_is_patched_once_and_an_unexpected_map_is_left_alone(self):
		self.assertIsNone(p.map_xml(self.new))
		self.assertIsNone(p.map_xml(MAP.replace('id="Flow_RV_2" sourceRef="Activity_RequestReview"', 'id="Flow_RV_2" sourceRef="Other"')))


class TestExecute(unittest.TestCase):
	def test_execute_writes_the_scripts_and_the_map_and_recompiles_it(self):
		scripts = {p.COMMENT: COMMENT_SCRIPT, p.WORK_ITEM_COMMENT: WORK_ITEM_COMMENT_SCRIPT}
		with patch.object(p, "frappe") as frappe, patch.object(p, "_recompile") as recompile:
			frappe.db.exists.side_effect = lambda doctype, name: name in scripts
			frappe.get_all.return_value = ["Software Development v6"]
			frappe.db.get_value.side_effect = lambda doctype, name, field: MAP if doctype == "BPMN Process Model" else scripts[name]
			p.execute()
		written = {call.args[1] for call in frappe.db.set_value.call_args_list}
		self.assertEqual(written, {p.COMMENT, p.WORK_ITEM_COMMENT, p.COMPARE, "Software Development v6"} - {p.COMPARE})
		recompile.assert_called_once_with("Software Development v6")


if __name__ == "__main__":
	unittest.main()

# Run by the Testing Agent acceptance suite.
