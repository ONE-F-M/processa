"""The Software Development fix loop: the three scripts run against a stand-in for frappe, and the verdict gateway reads the conditions of
the deployed map. Plain unittest: the scripts and the map are the saved copies of what runs on the site."""

import base64
import json
import os
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import jinja2

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "fix_loop")
NS = {"b": "http://www.omg.org/spec/BPMN/20100524/MODEL"}


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


READ, BRIEF, RECORD = (
	fixture("read_test_verdict.py.txt"),
	fixture("prepare_fix_brief.py.txt"),
	fixture("record_fix_round.py.txt"),
)
ROOT = ET.fromstring(fixture("software_development_with_fix_loop.xml").encode())


def flow(fid):
	return next(f for f in ROOT.iter("{{{}}}sequenceFlow".format(NS["b"])) if f.get("id") == fid)


def condition(fid):
	c = flow(fid).find("b:conditionExpression", NS)
	return c.text.strip() if c is not None else None


class World:
	"""The records the scripts read and write, and a Frappe stand-in over them."""

	def __init__(self, orchestrator=1, coding_agent="Dev Agent"):
		self.item = {
			"test_verdict": "",
			"test_run": None,
			"orchestrator": orchestrator,
			"pr_link": "https://github.com/ONE-F-M/x/pull/7",
		}
		self.comments = []
		self.delegations = [{"worker_agent": coding_agent}] if coding_agent else []
		self.tasks = {}
		self.runs = {}
		self.latest_task = None
		self.frappe = self._frappe()

	def _frappe(self):
		world = self

		class DB:
			def get_value(self, doctype, name, fields, as_dict=False):
				if doctype == "Work Item":
					if isinstance(fields, list):
						return {f: world.item.get(f) for f in fields}
					return world.item.get(fields)
				return world.tasks[name].get(fields)

			def set_value(self, doctype, name, field, value=None):
				world.item[field] = value

		class Doc:
			def add_comment(self, kind, text):
				world.comments.append(text)

		class Frappe:
			db = DB()

			def get_all(self, doctype, filters=None, fields=None, **_kw):
				if doctype == "Agent Delegation":
					return [SimpleNamespace(**row) for row in reversed(world.delegations)][:1]
				if doctype == "A2A Task":
					assert filters == {"caller_instance": "PI-1", "bpmn_id": "Activity_TA_Delegate"}, filters
					return [SimpleNamespace(name=world.latest_task)] if world.latest_task else []
				if doctype == "Agent Sandbox Run":
					row = world.runs.get(filters["caller_instance"])
					return [SimpleNamespace(result=json.dumps(row))] if row else []
				if doctype == "Comment":
					found = [c for c in world.comments if filters["content"][1].strip("%") in c]
					return [{"content": c} for c in reversed(found)][:1]
				return []

			@staticmethod
			def parse_json(text):
				return json.loads(text)

			def get_doc(self, doctype, name):
				return Doc()

		return Frappe()

	def testing_agent_run(self, n, verdict, rows=None, uploads=None, finish=True):
		"""What one Testing Agent run leaves: the A2A Task, its uploads, and the verdict on the Work Item. Returns what the engine stores
		as the result of a delegation that finished later: the A2A Task's own answer, or a2a_state and a2a_error."""
		name = f"A2A-T{n}"
		answer = {"verdict": rows or [], "pr_comment_url": f"https://github.com/ONE-F-M/x/pull/7#c{n}"}
		self.tasks[name] = {"result": json.dumps(answer), "instance": f"inst{n}"}
		self.runs[f"inst{n}"] = {"uploads": uploads or []}
		self.latest_task = name
		if finish:
			self.item["test_verdict"], self.item["test_run"] = verdict, name
		return answer if finish else {"a2a_state": "failed", "a2a_error": "the delegated task timed-out"}


FAILED_ROW = {
	"criterion": "AC2 Given a page When it opens Then it shows the title",
	"result": "Fail",
	"failing_assertion": "Expected: 'Leave'\nReceived: 'Leaves'",
	"failing_step": "expect.toHaveText",
	"reason": "The title is wrong.",
}
UPLOADS = [
	{"criterion": "AC2", "url": "https://x/video"},
	{"criterion": "AC2", "url": "https://x/shot", "kind": "screenshot"},
	{"criterion": "AC2", "url": "https://x/trace", "kind": "trace"},
]


def run_step(code, world, data):
	result = {}
	exec(
		code,
		{
			"frappe": world.frappe,
			"task_data": data,
			"result": result,
			"context_docname": "ITEM-1",
			"instance": SimpleNamespace(name="PI-1"),
		},
	)
	data.update(result)


def process(world, verdicts, fixer=None, orchestrator=1):
	"""Drive the loop as the map does. verdicts[i] is what the (i+1)th Testing Agent run decides."""
	data = {"orchestrator": orchestrator, "work_item": "ITEM-1", "pull_request": world.item["pr_link"]}
	runs = fixes = 0
	fixer = fixer or (lambda n: {"state": "completed", "text": "pushed a fix"})
	while True:
		verdict = verdicts[min(runs, len(verdicts) - 1)]
		kind = verdict if isinstance(verdict, str) else verdict["verdict"]
		finish = True if isinstance(verdict, str) else verdict.get("finish", True)
		rows = [FAILED_ROW] if kind == "Fail" else []
		data["testing_agent_result"] = world.testing_agent_run(
			runs + 1, kind, rows=rows, uploads=UPLOADS, finish=finish
		)
		runs += 1
		run_step(READ, world, data)
		if data["fix_needed"] and condition("Flow_FX_loop") == "fix_needed":
			run_step(BRIEF, world, data)
			fixes += 1
			data["fix_result"] = fixer(fixes)
			run_step(RECORD, world, data)
			continue
		return data, runs, fixes


class TestMap(unittest.TestCase):
	def test_the_conditions_and_the_default_are_in_the_map(self):
		self.assertEqual(
			(condition("Flow_FX_loop"), condition("Flow_FX_exhausted")), ("fix_needed", "fix_exhausted")
		)
		gateway = next(
			g
			for g in ROOT.iter("{{{}}}exclusiveGateway".format(NS["b"]))
			if g.get("id") == "Gateway_FX_verdict"
		)
		self.assertEqual(gateway.get("default"), "Flow_FX_default")
		self.assertIsNone(condition("Flow_FX_default"))

	def test_the_loop_returns_to_the_testing_agent_brief_and_the_rest_is_as_before(self):
		self.assertEqual(flow("Flow_FX_back").get("targetRef"), "Gateway_TA_merge")
		self.assertEqual(flow("Flow_TA_0").get("targetRef"), "Activity_TA_Brief")
		self.assertEqual(flow("Flow_FX_join").get("targetRef"), "Activity_SetReviewer")
		self.assertEqual(flow("Flow_RV_1").get("sourceRef"), "Activity_SetReviewer")

	def test_the_fix_delegation_has_a_time_limit_and_does_not_stop_the_process_when_it_fails(self):
		core = "{http://spiffworkflow.org/bpmn/schema/1.0/core}"
		node = next(
			n for n in ROOT.iter("{{{}}}serviceTask".format(NS["b"])) if n.get("id") == "Activity_FX_delegate"
		)
		self.assertEqual(node.get(core + "failOnError"), "false")
		self.assertEqual(json.loads(node.get(core + "connectorParams"))["timeout_minutes"], "60")


class TestRounds(unittest.TestCase):
	def test_pass_in_round_two_moves_on_with_a_comment_saying_how_many_rounds(self):
		world = World()
		data, runs, fixes = process(world, ["Fail", "Fail", "Pass"])
		self.assertEqual(
			(runs, fixes, data["fix_round"], data["fix_needed"], data["fix_exhausted"]),
			(3, 2, 2, False, False),
		)
		self.assertIn("The criteria passed after 2 fix rounds.", world.comments[-1])

	def test_the_loop_works_on_the_result_the_engine_stores_for_a_parked_delegation(self):
		world = World()
		data, runs, fixes = process(world, ["Fail", "Pass"])
		self.assertNotIn("a2a_task", data["testing_agent_result"])
		self.assertIn("verdict", data["testing_agent_result"])
		self.assertEqual((runs, fixes), (2, 1))

	def test_pass_in_round_one_says_round_singular(self):
		world = World()
		process(world, ["Fail", "Pass"])
		self.assertIn("passed after 1 fix round.", world.comments[-1])

	def test_a_pass_with_no_fix_round_adds_no_comment(self):
		world = World()
		_data, runs, fixes = process(world, ["Pass"])
		self.assertEqual((runs, fixes, world.comments), (1, 0, []))

	def test_fail_three_times_stops_after_three_rounds_and_reports_everything(self):
		world = World()
		data, runs, fixes = process(world, ["Fail"])
		self.assertEqual(
			(runs, fixes, data["fix_round"], data["fix_exhausted"], data["fix_needed"]),
			(4, 3, 3, True, False),
		)
		report = world.comments[-1]
		self.assertIn("fix rounds used up", report)
		self.assertIn("AC2 Given a page", report)
		self.assertIn("Failing assertion: Expected: 'Leave'", report)
		self.assertIn("Failing step: expect.toHaveText", report)
		for url in ("https://x/video", "https://x/shot", "https://x/trace"):
			self.assertIn(url, report)
		for n in (1, 2, 3):
			self.assertIn(f"Round {n} (Dev Agent): finished: pushed a fix", report)
		self.assertIn("The last Testing Agent comment", report)

	def test_the_exhausted_email_shows_the_report_the_script_wrote(self):
		world = World()
		process(world, ["Fail"])
		node = next(
			n for n in ROOT.iter("{{{}}}serviceTask".format(NS["b"])) if n.get("id") == "Activity_FX_notify"
		)
		body = base64.b64decode(node.get("{http://spiffworkflow.org/bpmn/schema/1.0/core}emailBody")).decode()
		doc = SimpleNamespace(
			name="ITEM-1",
			title="T",
			test_verdict="Fail",
			pr_reviewer_user="a@b",
			pr_link="https://github.com/x/pull/7",
		)
		html = jinja2.Environment().from_string(body).render(doc=doc, frappe=world.frappe)
		self.assertIn("still finds failing criteria", html)
		self.assertIn("AC2 Given a page", html)
		self.assertIn("Round 3 (Dev Agent)", html)

	def test_the_fix_brief_carries_the_criterion_assertion_step_and_links(self):
		world = World()
		data, _runs, _fixes = process(world, ["Fail", "Pass"])
		brief = data["fix_instruction"]
		self.assertIn("fix round 1 of 3", brief)
		for text in (
			"FAILED: AC2 Given a page",
			"Failing assertion: Expected: 'Leave'",
			"Failing step: expect.toHaveText",
			"video https://x/video",
			"screenshot https://x/shot",
			"trace https://x/trace",
			"same branch",
		):
			self.assertIn(text, brief)

	def test_the_second_brief_says_what_the_first_round_did(self):
		world = World()
		data, _runs, _fixes = process(world, ["Fail", "Fail", "Pass"])
		self.assertIn("Round 1: finished: pushed a fix", data["fix_instruction"])

	def test_a_testing_agent_run_that_records_nothing_after_a_fix_round_never_reads_as_the_old_fail(self):
		world = World()
		data, runs, fixes = process(world, ["Fail", {"verdict": "Fail", "finish": False}])
		self.assertEqual(
			(runs, fixes, data["test_outcome"], data["fix_needed"], data["fix_exhausted"]),
			(2, 1, "Error", False, False),
		)


class TestNoRound(unittest.TestCase):
	def test_could_not_test_and_error_and_not_tested_start_no_round(self):
		for verdict in ("Could not test", "Error", "Not tested"):
			world = World()
			data, runs, fixes = process(world, [verdict])
			self.assertEqual(
				(runs, fixes, data["fix_needed"], data["fix_exhausted"]), (1, 0, False, False), verdict
			)

	def test_a_run_that_recorded_no_verdict_is_an_error_not_the_old_fail(self):
		world = World()
		world.item["test_verdict"], world.item["test_run"] = "Fail", "A2A-OLD"
		data, _runs, fixes = process(world, [{"verdict": "Fail", "finish": False}])
		self.assertEqual((fixes, data["test_outcome"], data["fix_needed"]), (0, "Error", False))

	def test_a_testing_agent_that_gave_no_task_is_an_error(self):
		world = World()
		data = {"orchestrator": 1, "testing_agent_result": None}
		run_step(READ, world, data)
		self.assertEqual((data["test_outcome"], data["fix_needed"]), ("Error", False))

	def test_a_work_item_a_person_built_starts_no_coding_agent(self):
		world = World(orchestrator=0)
		data, runs, fixes = process(world, ["Fail"], orchestrator=0)
		self.assertEqual((runs, fixes, data["fix_needed"], data["fix_exhausted"]), (1, 0, False, False))

	def test_a_fail_with_no_coding_agent_on_record_says_so_and_carries_on(self):
		world = World(coding_agent=None)
		_data, runs, fixes = process(world, ["Fail"])
		self.assertEqual((runs, fixes), (1, 0))
		self.assertIn("no fix round started", world.comments[-1])


class TestErrors(unittest.TestCase):
	def test_a_fix_round_that_errors_counts_as_a_round_and_the_message_names_it(self):
		world = World()

		def fixer(n):
			return (
				{"state": "failed", "error": "deadline of 60 minutes passed"}
				if n == 2
				else {"state": "completed", "text": "pushed"}
			)

		data, _runs, fixes = process(world, ["Fail"], fixer=fixer)
		self.assertEqual((fixes, data["fix_round"], data["fix_exhausted"]), (3, 3, True))
		self.assertIn(
			"Round 2 (Dev Agent): did not finish (errored or timed out): deadline of 60 minutes passed",
			world.comments[-1],
		)

	def test_a_round_that_finished_later_reads_as_finished_and_one_that_timed_out_says_so(self):
		world = World()
		answers = {
			1: {"text": "the title is fixed"},
			2: {"a2a_state": "timed-out", "a2a_error": "the delegated task passed its deadline"},
			3: {"state": "refused", "text": "Nothing was started."},
		}
		_data, _runs, fixes = process(world, ["Fail"], fixer=lambda n: answers[n])
		self.assertEqual(fixes, 3)
		report = world.comments[-1]
		self.assertIn("Round 1 (Dev Agent): finished: the title is fixed", report)
		self.assertIn(
			"Round 2 (Dev Agent): did not finish (errored or timed out): the delegated task passed its deadline",
			report,
		)
		self.assertIn(
			"Round 3 (Dev Agent): did not finish (errored or timed out): Nothing was started.", report
		)

	def test_a_fix_round_with_no_answer_at_all_counts_too(self):
		world = World()
		data, _runs, fixes = process(world, ["Fail", "Pass"], fixer=lambda n: None)
		self.assertEqual((fixes, data["fix_round"]), (1, 1))
		self.assertIn("did not finish (errored or timed out): no answer", data["fix_history"][0]["outcome"])


if __name__ == "__main__":
	unittest.main()
