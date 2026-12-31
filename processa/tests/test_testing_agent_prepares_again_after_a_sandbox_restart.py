"""A lost test site is prepared again once, in the agent prompts and on the re-test path."""

import io
import unittest

from SpiffWorkflow import TaskState
from SpiffWorkflow.bpmn.workflow import BpmnWorkflow
from SpiffWorkflow.dmn.parser import BpmnDmnParser

from processa.patches.v1_0 import testing_agent_prepares_again_after_a_sandbox_restart as p

LOST = {"dev_agent_state": "failed", "dev_agent_error": "the sandbox was restarted and lost the prepared site"}
OTHER = {"dev_agent_state": "failed", "dev_agent_error": "bench migrate failed"}
OK = {"pr_url": ""}


def service(task_id, incoming, outgoing):
	return (
		f'<serviceTask id="{task_id}" name="{task_id}" ns1:failOnError="true">'
		f"<incoming>{incoming}</incoming><outgoing>{outgoing}</outgoing></serviceTask>"
	)


MAP = (
	'<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:ns1="http://spiffworkflow.org/bpmn/schema/1.0/core" '
	'xmlns:ns4="http://www.omg.org/spec/DD/20100524/DC" xmlns:ns5="http://www.omg.org/spec/DD/20100524/DI" '
	'targetNamespace="t"><process id="p" isExecutable="true">'
	'<startEvent id="start"><outgoing>F_rt0</outgoing></startEvent>'
	'<sequenceFlow id="F_rt0" sourceRef="start" targetRef="rt_prepare" />'
	+ service("rt_prepare", "F_rt0", "F_rt1")
	+ '<sequenceFlow id="F_rt1" sourceRef="rt_prepare" targetRef="rt_checkout" />'
	+ service("rt_checkout", "F_rt1", "F_rt2")
	+ '<sequenceFlow id="F_rt2" sourceRef="rt_checkout" targetRef="gw_rt_loop" />'
	'<exclusiveGateway id="gw_rt_loop"><incoming>F_rt2</incoming><outgoing>F_rt3</outgoing></exclusiveGateway>'
	'<sequenceFlow id="F_rt3" sourceRef="gw_rt_loop" targetRef="end" />'
	'<endEvent id="end"><incoming>F_rt3</incoming></endEvent></process>'
	'<bpmndi:BPMNDiagram id="d"><bpmndi:BPMNPlane id="pl" bpmnElement="p">'
	'<bpmndi:BPMNShape id="s_di" bpmnElement="start"><ns4:Bounds x="0" y="0" width="36" height="36" /></bpmndi:BPMNShape>'
	'<bpmndi:BPMNEdge id="F_rt0_di" bpmnElement="F_rt0"><ns5:waypoint x="0" y="0" /><ns5:waypoint x="1" y="1" /></bpmndi:BPMNEdge>'
	"</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></definitions>"
)


def run(first_checkout):
	"""The re-test tasks the patched map runs when the first checkout returns this."""
	parser = BpmnDmnParser()
	parser.add_bpmn_io(io.BytesIO(p.bpmn(MAP).encode()), filename="t.bpmn")
	workflow = BpmnWorkflow(parser.get_spec("p"))
	workflow.script_engine.evaluate = lambda task, expression, **kwargs: eval(expression, dict(task.data))
	ran = []
	while ready := workflow.get_tasks(state=TaskState.READY):
		task = ready[0]
		bpmn_id = task.task_spec.bpmn_id or ""
		if bpmn_id.startswith("rt_"):
			ran.append(bpmn_id)
			if bpmn_id == "rt_checkout":
				task.data["rt_checkout_result"] = first_checkout
			task.complete()
		else:
			task.run()
	assert workflow.completed
	return ran


class RetryBranchTest(unittest.TestCase):
	def test_a_good_checkout_goes_on(self):
		self.assertEqual(run(OK), ["rt_prepare", "rt_checkout"])

	def test_a_restarted_sandbox_is_prepared_and_checked_out_once_more(self):
		self.assertEqual(run(LOST), ["rt_prepare", "rt_checkout", "rt_prepare_again", "rt_checkout_again"])

	def test_another_failure_only_checks_out_again(self):
		self.assertEqual(run(OTHER), ["rt_prepare", "rt_checkout", "rt_checkout_again"])

	def test_a_checkout_with_no_result_is_not_read_as_good(self):
		self.assertEqual(run(None), ["rt_prepare", "rt_checkout", "rt_checkout_again"])

	def test_only_the_first_checkout_may_fail_without_stopping(self):
		xml = p.bpmn(MAP)
		self.assertIn('id="rt_checkout_again" name="Again: rt_checkout" ns1:failOnError="true"', xml)
		self.assertIn('ns1:failOnError="false" ns1:resultVariable="rt_checkout_result"', xml)

	def test_a_patched_or_unknown_map_is_left_alone(self):
		self.assertIsNone(p.bpmn(p.bpmn(MAP)))
		self.assertIsNone(p.bpmn(MAP.replace('id="F_rt2" sourceRef', 'id="F_other" sourceRef')))


class PromptTest(unittest.TestCase):
	def test_the_prompt_retries_once(self):
		changed = p.prompt(f"3. checkout_pr_head. {p.OLD_SENTENCE}\n4. next")
		self.assertIn("call prepare_site once more", changed)
		self.assertIsNone(p.prompt(changed))
		self.assertIsNone(p.prompt("edited by hand"))


if __name__ == "__main__":
	unittest.main()
