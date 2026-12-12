"""A re-test after a fix round reuses the earlier run: the decision script, the replay loop, the brief's re-test line, and the routing of the
deployed Testing Agent map. Plain unittest: the scripts and the map are the saved copies of what runs on the site."""

import json
import os
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from typing import ClassVar

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "fix_loop")
NS = {"b": "http://www.omg.org/spec/BPMN/20100524/MODEL"}
CORE = "{http://spiffworkflow.org/bpmn/schema/1.0/core}"


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


DECIDE, NEXT, BRIEF = (
	fixture("decide_retest.py.txt"),
	fixture("next_replay_step.py.txt"),
	fixture("testing_agent_prepare_brief.py.txt"),
)
ROOT = ET.fromstring(fixture("testing_agent_with_retest.xml").encode())
OLD_RUN, NEW_TASK, NEW_RUN = "ta-A2A303870", "A2A-304100", "ta-A2A304100"


def flows_of(gateway):
	return [f for f in ROOT.iter("{{{}}}sequenceFlow".format(NS["b"])) if f.get("sourceRef") == gateway]


def choose(gateway, **names):
	"""The flow an exclusive gateway takes: the first whose condition holds, else its default."""
	node = next(g for g in ROOT.iter("{{{}}}exclusiveGateway".format(NS["b"])) if g.get("id") == gateway)
	for f in flows_of(gateway):
		cond = f.find("b:conditionExpression", NS)
		if cond is not None and eval(cond.text.strip(), {}, dict(names)):
			return f.get("id")
	return node.get("default")


def row(action, args=None, result=None):
	payload = {"action": action, "args": {"run_id": OLD_RUN, **(args or {})}}
	return SimpleNamespace(
		action=action, request_payload=json.dumps(payload), result=json.dumps(result or {})
	)


def spec(name, version=1):
	login = f"  await h.loginAs(page, 'system-manager.{OLD_RUN}@sandbox.test');"
	return f"// ASSERT AC1: shows the title (UI)\n// v{version} {name}\ntest('AC1 x @ui', async () => {{\n{login}\n}});\n"


EARLIER_ROWS = [
	row("prepare_site", {"roles": "System Manager"}),
	row("checkout_pr_head", {"pr_number": "7"}),
	row("get_value"),
	row(
		"seed_docs",
		{"docs": [{"doctype": "AI Agent Configuration", "agent_id": "a"}]},
		{"inserted": 0, "failed": 1},
	),
	row(
		"seed_docs",
		{"docs": [{"doctype": "AI Agent Configuration", "agent_id": "b", "name_hint": OLD_RUN}]},
		{"inserted": 1, "failed": 0},
	),
	row("write_spec", {"file": "ac1.spec.js", "content": spec("first", version=1)}),
	row("write_spec", {"file": "ac2.spec.js", "content": spec("ac2")}),
	row("run_specs"),
	row("write_spec", {"file": "ac1.spec.js", "content": spec("second", version=2)}),
	row("run_pr_tests"),
	row("run_specs"),
	row("run_specs_on_base"),
	row("write_spec", {"file": "ac3.spec.js", "content": spec("never ran")}),
]
EARLIER_DATA = {
	"criteria": ["AC1 [ui] Given a When b Then c", "AC2 [ui] Given d When e Then f"],
	"criteria_source": "coding_agent",
	"criteria_check": {"mismatch": False},
}


class World:
	def __init__(
		self,
		instruction="Test the PR.\n\nRe-test of A2A-303870: reuse its criteria.",
		rows=None,
		data=None,
		state="completed",
		instance="inst1",
	):
		self.request = {"instruction": instruction}
		self.task = {"state": state, "instance": instance} if instance else {}
		self.rows = EARLIER_ROWS if rows is None else rows
		self.data = EARLIER_DATA if data is None else data
		self.asked = []

	@property
	def frappe(self):
		world = self

		class DB:
			def get_value(self, doctype, name, fields, as_dict=False):
				if doctype == "A2A Task":
					return dict(world.task)
				return json.dumps({"data": world.data})

		class Frappe:
			db = DB()

			def get_all(self, doctype, filters=None, fields=None, **_kw):
				world.asked.append((doctype, dict(filters or {})))
				return list(world.rows)

			@staticmethod
			def parse_json(value):
				return json.loads(value)

			@staticmethod
			def as_json(value):
				return json.dumps(value)

		return Frappe()


def decide(world):
	result = {}
	doc = SimpleNamespace(request_payload=json.dumps(world.request))
	exec(DECIDE, {"frappe": world.frappe, "doc": doc, "result": result, "context_docname": NEW_TASK})
	return result


class TestDecision(unittest.TestCase):
	def test_a_run_without_the_line_is_a_full_test_and_changes_nothing_else(self):
		out = decide(World(instruction="Test the pull request.\n\nAcceptance criteria: AC1 x"))
		self.assertEqual(out, {"retest": False})

	def test_the_line_with_a_complete_earlier_run_makes_it_a_re_test(self):
		out = decide(World())
		self.assertTrue(out["retest"])
		self.assertEqual(
			(out["retest_of"], out["criteria"], out["criteria_count"]),
			("A2A-303870", EARLIER_DATA["criteria"], 2),
		)
		self.assertEqual(
			(out["criteria_source"], out["roles"], out["escalated"]), ("coding_agent", "System Manager", True)
		)
		self.assertEqual((out["replay_unit"], out["replay_base"], out["replay_index"]), (True, True, 0))
		self.assertIn("no criterion read, written or approved again", out["testing_agent_report"])

	def test_it_asks_for_the_completed_sandbox_rows_of_the_earlier_instance(self):
		world = World()
		decide(world)
		self.assertEqual(
			world.asked, [("Agent Sandbox Run", {"caller_instance": "inst1", "state": "completed"})]
		)

	def test_the_queue_has_the_seeds_that_went_in_then_the_final_spec_files(self):
		queue = decide(World())["replay_queue"]
		self.assertEqual([q["kind"] for q in queue], ["seed_docs", "write_spec", "write_spec"])
		self.assertEqual([q.get("file") for q in queue[1:]], ["ac1.spec.js", "ac2.spec.js"])

	def test_a_seed_that_failed_is_not_replayed(self):
		queue = decide(World())["replay_queue"]
		ids = [d["agent_id"] for q in queue if q["kind"] == "seed_docs" for d in q["docs"]]
		self.assertEqual(ids, ["b"])

	def test_the_later_write_of_a_file_wins_and_a_file_written_after_the_last_run_is_left_out(self):
		queue = {
			q["file"]: q["content"] for q in decide(World())["replay_queue"] if q["kind"] == "write_spec"
		}
		self.assertIn("// v2 second", queue["ac1.spec.js"])
		self.assertNotIn("ac3.spec.js", queue)

	def test_the_earlier_run_id_becomes_the_new_one_in_specs_and_seeds_and_the_assertion_lines_are_unchanged(
		self,
	):
		queue = decide(World())["replay_queue"]
		blob = json.dumps(queue)
		self.assertNotIn(OLD_RUN, blob)
		self.assertIn(f"system-manager.{NEW_RUN}@sandbox.test", blob)
		self.assertIn("// ASSERT AC1: shows the title (UI)", queue[1]["content"])

	def test_an_earlier_run_that_cannot_be_loaded_in_full_is_a_full_test(self):
		cases = {
			"not completed": World(state="timed-out"),
			"no instance": World(instance=""),
			"no criteria": World(data={"criteria": []}),
			"no specs": World(rows=[row("prepare_site"), row("run_specs")]),
			"no run_specs": World(
				rows=[row("prepare_site"), row("write_spec", {"file": "a.spec.js", "content": "x"})]
			),
		}
		for name, world in cases.items():
			self.assertEqual(decide(world), {"retest": False}, name)

	def test_flags_are_false_when_the_earlier_run_had_no_unit_tests_or_base_run(self):
		rows = [r for r in EARLIER_ROWS if r.action not in ("run_pr_tests", "run_specs_on_base")]
		out = decide(World(rows=rows))
		self.assertEqual((out["replay_unit"], out["replay_base"]), (False, False))


def replay(queue, errors=()):
	"""Run the replay loop as the map does, with the gateway conditions of the XML. Returns the steps taken and the final data."""
	data = {"replay_queue": queue, "replay_index": 0, "replay_errors": []}
	taken, n = [], 0
	while True:
		result = {}
		exec(NEXT, {"task_data": data, "result": result, "frappe": SimpleNamespace(as_json=json.dumps)})
		data.update(result)
		taken_flow = choose("gw_rt_more", replay_more=data["replay_more"], replay_kind=data["replay_kind"])
		if taken_flow == "F_rt_done":
			return taken, data
		taken.append((taken_flow, data["file"] or "docs"))
		if n < len(errors) and errors[n]:
			data["error"] = errors[n]
		n += 1


class TestReplay(unittest.TestCase):
	QUEUE: ClassVar[list] = [
		{"kind": "seed_docs", "docs": [{"doctype": "X"}]},
		{"kind": "write_spec", "file": "a.spec.js", "content": "A"},
		{"kind": "write_spec", "file": "b.spec.js", "content": "B"},
	]

	def test_every_item_is_taken_once_in_order_by_the_right_tool_step(self):
		taken, data = replay(self.QUEUE)
		self.assertEqual(
			taken, [("F_rt_seed", "docs"), ("F_rt_spec", "a.spec.js"), ("F_rt_spec", "b.spec.js")]
		)
		self.assertEqual((data["replay_index"], data["replay_more"]), (3, False))

	def test_an_empty_queue_goes_straight_on(self):
		taken, _data = replay([])
		self.assertEqual(taken, [])

	def test_an_error_a_tool_step_left_is_kept_and_cleared(self):
		_taken, data = replay(self.QUEUE, errors=("seed failed", None, "spec failed"))
		self.assertEqual(data["replay_errors"], ["seed failed", "spec failed"])
		self.assertIsNone(data["error"])

	def test_the_spec_step_sees_the_file_and_content_and_the_seed_step_the_docs_as_json_text(self):
		data = {"replay_queue": self.QUEUE, "replay_index": 0}
		seen = []
		for _ in range(2):
			result = {}
			exec(NEXT, {"task_data": data, "result": result, "frappe": SimpleNamespace(as_json=json.dumps)})
			data.update(result)
			seen.append((data["file"], data["content"], data["docs"]))
		self.assertEqual(seen, [("", None, '[{"doctype": "X"}]'), ("a.spec.js", "A", None)])


class TestBrief(unittest.TestCase):
	def brief(self, fix_round, test_run):
		out = {}
		item = SimpleNamespace(
			name="ITEM-1",
			description="<p>Acceptance criteria</p><p>AC1 x</p>",
			pr_link="https://github.com/ONE-F-M/x/pull/7",
			target_app="x",
			git_branch="staging",
		)
		frappe = SimpleNamespace(db=SimpleNamespace(get_value=lambda *args: test_run))
		exec(BRIEF, {"doc": item, "task_data": {"fix_round": fix_round}, "result": out, "frappe": frappe})
		return out["instruction"]

	def test_after_a_fix_round_the_brief_names_the_run_to_repeat(self):
		self.assertIn(
			"Re-test of A2A-1: reuse its criteria, seeded data and specs on the new commit.",
			self.brief(1, "A2A-1"),
		)

	def test_the_first_run_and_a_round_with_no_earlier_run_get_the_brief_as_before(self):
		self.assertNotIn("Re-test of", self.brief(0, "A2A-1"))
		self.assertNotIn("Re-test of", self.brief(1, ""))


class TestRouting(unittest.TestCase):
	def test_a_normal_run_routes_as_before(self):
		for tier, count, expected in (
			("sonnet", 3, "F_sonnet"),
			("opus", 3, "F_opus"),
			("sonnet", 0, "F_no_testable"),
			("opus", 0, "F_no_testable"),
		):
			self.assertEqual(
				choose("gw_tier", retest=False, review_tier=tier, testable_count=count),
				expected,
				(tier, count),
			)

	def test_a_re_test_replays_instead_of_calling_a_model(self):
		for tier in ("sonnet", "opus"):
			self.assertEqual(
				choose("gw_tier", retest=True, review_tier=tier, testable_count=3), "F_retest", tier
			)

	def test_a_re_test_with_nothing_testable_skips_as_a_normal_run_does(self):
		self.assertEqual(
			choose("gw_tier", retest=True, review_tier="sonnet", testable_count=0), "F_no_testable"
		)

	def test_the_decision_step_sits_between_reading_the_instruction_and_the_criteria_check(self):
		flows = {
			f.get("id"): (f.get("sourceRef"), f.get("targetRef"))
			for f in ROOT.iter("{{{}}}sequenceFlow".format(NS["b"]))
		}
		self.assertEqual(
			(flows["F2"], flows["F2_mode"]), (("read_instruction", "ta_mode"), ("ta_mode", "gw_has_criteria"))
		)

	def test_the_replay_ends_where_a_model_run_ends(self):
		flows = {
			f.get("id"): (f.get("sourceRef"), f.get("targetRef"))
			for f in ROOT.iter("{{{}}}sequenceFlow".format(NS["b"]))
		}
		self.assertEqual((flows["F_rt_nobase"][1], flows["F_rt10"][1]), ("gw_ready", "gw_ready"))
		self.assertEqual(flows["F_ready"], ("gw_ready", "compute_verdict"))

	def test_the_unit_and_base_steps_run_only_when_the_earlier_run_did(self):
		self.assertEqual(choose("gw_rt_unit", replay_unit=True), "F_rt_unit")
		self.assertEqual(choose("gw_rt_unit", replay_unit=False), "F_rt_nounit")
		self.assertEqual(choose("gw_rt_base", replay_base=True), "F_rt_base")
		self.assertEqual(choose("gw_rt_base", replay_base=False), "F_rt_nobase")

	def test_the_replay_steps_are_sandbox_connector_operations_not_script_tasks(self):
		ids = ("rt_prepare", "rt_checkout", "rt_seed", "rt_spec", "rt_unit", "rt_run", "rt_base")
		steps = {e.get("id"): e for e in ROOT.iter() if e.get("id") in ids}
		self.assertEqual(len(steps), 7)
		operations = (
			("rt_prepare", "prepare_site"),
			("rt_checkout", "checkout_pr_head"),
			("rt_seed", "seed_docs"),
			("rt_spec", "write_spec"),
			("rt_unit", "run_pr_tests"),
			("rt_run", "run_specs"),
			("rt_base", "run_specs_on_base"),
		)
		for node, op in operations:
			found = (
				steps[node].tag.split("}")[1],
				steps[node].get(CORE + "connectorId"),
				steps[node].get(CORE + "operation"),
			)
			self.assertEqual(found, ("serviceTask", "agent_sandbox", op), node)
		self.assertIn("task_data.docs", steps["rt_seed"].get(CORE + "connectorParams"))
		self.assertIn("task_data.content", steps["rt_spec"].get(CORE + "connectorParams"))

	def test_the_only_new_script_tasks_are_the_two_small_ones_without_backend_calls(self):
		scripts = {e.get("id") for e in ROOT.iter("{{{}}}scriptTask".format(NS["b"]))} & {
			"ta_mode",
			"rt_next",
			"rt_seed",
			"rt_spec",
		}
		self.assertEqual(scripts, {"ta_mode", "rt_next"})

	def test_the_criteria_reader_model_is_not_reached_on_a_re_test(self):
		self.assertEqual(choose("gw_has_criteria", criteria_count=2), "F2b")


if __name__ == "__main__":
	unittest.main()
