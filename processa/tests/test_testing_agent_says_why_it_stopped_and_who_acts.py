"""A run that stops says why, an unmet criterion carries a reason_detail, and the Work Item comment says who acts next."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.agents_sandbox import scoreboard, stop_reason
from processa.patches.v1_0 import testing_agent_says_why_it_stopped_and_who_acts as p
from processa.processa_connectors.operations import github as gh

FIXTURES = Path(__file__).parent / "fixtures" / "testing_agent"
SCRIPTS = {
	"Testing Agent: Compute Verdict": "Testing_Agent_Compute_Verdict_stg",
	"Testing Agent Write A2A Result": "Testing_Agent_Write_A2A_Result_stg",
	"Dev Agent Write A2A Result": "Dev_Agent_Write_A2A_Result_stg",
	"Frontend Agent: Answer the Caller": "Frontend_Agent_Answer_the_Caller_stg",
	"Mobile App Agent: Answer the Caller": "Mobile_App_Agent_Answer_the_Caller_stg",
	"Testing Agent: Prepare PR Comment": "Testing_Agent_Prepare_PR_Comment_stg",
	"Testing Agent: Comment on the Work Item": "Testing_Agent_Comment_on_the_Work_Item_stg",
}
FALLBACK = "finished but produced no report"


def source(name):
	return (FIXTURES / f"{SCRIPTS[name]}.py.txt").read_text()


def patched(name):
	return p.edited(source(name), name)


def row(**fields):
	return SimpleNamespace(**fields)


def facts(**over):
	base = {
		"model": None,
		"lost": False,
		"setup_error": None,
		"spec_written": True,
		"rejections": {},
		"last_step": "write_spec",
		"replay_errors": [],
		"has_records": True,
	}
	return {**base, **over}


def model(code, message="", step="test_sonnet"):
	return row(error_code=code, error_message=message, bpmn_label="", bpmn_id=step)


def compute(run_facts, head=None, base=None, label="ui"):
	"""Run the patched Compute Verdict for one criterion, AC1, with these run facts and spec results."""
	frappe = MagicMock()
	frappe.parse_json = json.loads

	def get_all(doctype, filters=None, **kwargs):
		action = (filters or {}).get("action")
		results = {"run_specs": head, "run_specs_on_base": base}.get(action)
		return [row(result=json.dumps({"results": results}))] if results else []

	frappe.get_all.side_effect = get_all
	env = {
		"frappe": frappe,
		"instance": row(name="inst-1"),
		"result": {},
		"task_data": {
			"criteria": ["AC1 Open the page"],
			"criteria_triage": [{"id": "AC1", "label": label, "reason": ""}],
		},
	}
	with patch.object(stop_reason, "run_facts", return_value=run_facts):
		exec(patched("Testing Agent: Compute Verdict"), env)
	return env["result"]["verdict"][0]


class TestReasonDetailOnTheVerdict(unittest.TestCase):
	def test_tool_call_limit_reached(self):
		entry = compute(facts(model=model("TURN_CAP_REACHED")))
		self.assertEqual(
			(entry["reason_kind"], entry["reason_detail"]), ("agent_failure", "tool-call limit reached")
		)

	def test_model_timed_out(self):
		self.assertEqual(compute(facts(model=model("TIMEOUT")))["reason_detail"], "model timed out")
		self.assertEqual(
			compute(facts(model=model("FAILED_MODEL_CALL", "Request timed out")))["reason_detail"],
			"model timed out",
		)

	def test_assertions_rejected_three_times(self):
		self.assertEqual(
			compute(facts(rejections={"AC1": 3}))["reason_detail"], "assertions rejected three times"
		)
		self.assertEqual(compute(facts(rejections={"AC1": 2}))["reason_detail"], "other")

	def test_sandbox_container_lost(self):
		self.assertEqual(compute(facts(lost=True))["reason_detail"], "sandbox container lost")

	def test_no_spec_written(self):
		self.assertEqual(compute(facts(spec_written=False))["reason_detail"], "no spec written")

	def test_spec_also_passes_on_the_base(self):
		passed = [{"criterion": "AC1", "status": "passed"}]
		entry = compute(facts(), head=passed, base=passed)
		self.assertEqual(
			(entry["result"], entry["reason_kind"], entry["reason_detail"]),
			("Could not test", "agent_failure", "spec also passes on the base"),
		)

	def test_a_cause_outside_the_list_is_other_with_the_raw_message(self):
		entry = compute(
			facts(model=model("REPEATED_TOOL_ERROR", "write_spec failed twice: setTimeout is too long"))
		)
		self.assertEqual(entry["reason_detail"], "other")
		self.assertIn("REPEATED_TOOL_ERROR", entry["reason"])
		self.assertIn("setTimeout is too long", entry["reason"])

	def test_all_specs_skipped_is_other_and_keeps_its_reason(self):
		entry = compute(facts(), head=[{"criterion": "AC1", "status": "skipped"}])
		self.assertEqual(
			(entry["reason_detail"], entry["reason"]), ("other", "All of its specs were skipped.")
		)

	def test_a_failed_prepare_site_is_environment_with_the_steps_error(self):
		entry = compute(facts(setup_error=("prepare_site", "bench build failed: out of memory")))
		self.assertEqual(entry["reason_kind"], "environment")
		self.assertIn("bench build failed: out of memory", entry["reason"])
		self.assertNotIn("reason_detail", entry)

	def test_a_criterion_that_passes_carries_no_detail(self):
		entry = compute(facts(), head=[{"criterion": "AC1", "status": "passed"}])
		self.assertEqual(entry["result"], "Pass")
		self.assertNotIn("reason_detail", entry)


class TestRunFacts(unittest.TestCase):
	def facts(self, ai_runs, sandbox_runs):
		def get_all(doctype, filters=None, **kwargs):
			if doctype == "Agent Sandbox Run":
				return sandbox_runs
			return [
				r
				for r in ai_runs
				if (r.bpmn_id == "assertion_checker") == (filters.get("bpmn_id") == "assertion_checker")
			]

		with patch.object(stop_reason, "frappe") as frappe:
			frappe.get_all.side_effect = get_all
			return stop_reason.run_facts("inst-1")

	def test_it_reads_the_failed_step_the_lost_container_and_the_setup_error(self):
		ai = [
			row(
				error_code="TURN_CAP_REACHED",
				error_message="cap",
				bpmn_label="Test",
				bpmn_id="test_sonnet",
				final_output="",
			)
		]
		sandbox = [
			row(action="prepare_site", state="failed", error_message="no space"),
			row(action="write_spec", state="stale", error_message=""),
		]
		out = self.facts(ai, sandbox)
		self.assertEqual(out["model"].error_code, "TURN_CAP_REACHED")
		self.assertEqual(
			(out["lost"], out["setup_error"], out["spec_written"], out["last_step"]),
			(True, ("prepare_site", "no space"), True, "write_spec"),
		)

	def test_it_counts_the_runs_of_the_checker_that_rejected_each_criterion(self):
		rejected = row(
			error_code=None,
			error_message=None,
			bpmn_label="",
			bpmn_id="assertion_checker",
			final_output="REJECTED | AC1: x | too vague\nAPPROVED | AC2: y",
		)
		self.assertEqual(self.facts([rejected, rejected, rejected], [])["rejections"], {"AC1": 3})

	def test_no_rows_means_the_records_could_not_be_read(self):
		self.assertFalse(self.facts([], [])["has_records"])


class TestNoReportText(unittest.TestCase):
	def text(self, run_facts, verdict=None, instance="inst-1"):
		with (
			patch.object(stop_reason, "frappe") as frappe,
			patch.object(stop_reason, "run_facts", return_value=run_facts),
		):
			frappe.db.get_value.return_value = instance
			return stop_reason.no_report_text("A2A-1", "Testing Agent", verdict)

	def test_it_names_the_last_step_and_the_reason(self):
		text = self.text(facts(model=model("TURN_CAP_REACHED"), last_step="browser_snapshot"))
		self.assertIn("stopped after browser_snapshot", text)
		self.assertIn("used all its tool calls", text)
		self.assertNotIn(FALLBACK, text)

	def test_an_unlisted_code_gives_the_code_and_the_raw_message(self):
		text = self.text(facts(model=model("BUDGET_EXCEEDED", "over the run budget")))
		self.assertIn("BUDGET_EXCEEDED: over the run budget", text)

	def test_a_lost_container_and_a_failed_setup_are_named(self):
		self.assertIn("sandbox container was lost", self.text(facts(lost=True)))
		self.assertIn(
			"could not be set up (checkout_pr_head): boom",
			self.text(facts(setup_error=("checkout_pr_head", "boom"))),
		)

	def test_unreadable_records_say_so_and_give_the_run_id(self):
		self.assertEqual(
			self.text({"has_records": False}), "The run records could not be read. Run id: inst-1."
		)

	def test_a_run_with_no_instance_gives_the_task_as_the_run_id(self):
		self.assertEqual(self.text({}, instance=None), "The run records could not be read. Run id: A2A-1.")

	def test_a_run_that_skipped_the_model_because_nothing_is_testable_says_so(self):
		text = self.text(facts(last_step="", model=None), verdict=[{"result": "Could not test"}])
		self.assertEqual(text, "The Testing Agent ran no test: no criterion could be tested here.")


class TestResultScripts(unittest.TestCase):
	def run_script(self, name, **env):
		frappe = MagicMock()
		frappe.get_all.return_value = []
		frappe.as_json.side_effect = json.dumps
		scope = {"frappe": frappe, "context_docname": "A2A-1", "result": {}, "task_data": {}, **env}
		with (
			patch.object(stop_reason, "no_report_text", return_value="STOPPED TEXT") as text,
			patch("processa.a2a.delegation.sync_from_task"),
			patch("processa.processa_engine.agent_runtime.turn_state.clear_turn"),
		):
			exec(patched(name), scope)
		return json.loads(frappe.db.set_value.call_args.args[2]["result"])["text"], text

	def test_each_agent_follows_the_same_rule(self):
		cases = (
			("Testing Agent Write A2A Result", {"testing_agent_report": ""}, "Testing Agent"),
			("Dev Agent Write A2A Result", {"dev_agent_result": ""}, "Dev Agent"),
			("Frontend Agent: Answer the Caller", {"task_data": {"ai_result": ""}}, "Frontend Agent"),
			("Mobile App Agent: Answer the Caller", {"task_data": {"ai_result": ""}}, "Mobile App Agent"),
		)
		for name, env, label in cases:
			with self.subTest(name):
				answer, text = self.run_script(name, **env)
				self.assertEqual(answer, "STOPPED TEXT")
				self.assertEqual(text.call_args.args[:2], ("A2A-1", label))

	def test_a_report_that_exists_is_kept(self):
		answer, text = self.run_script("Testing Agent Write A2A Result", testing_agent_report="All done.")
		text.assert_not_called()
		self.assertEqual(answer, "All done.")

	def test_no_script_still_holds_the_fallback_sentence(self):
		for name in list(SCRIPTS)[1:5]:
			self.assertNotIn(FALLBACK, patched(name))


COULD_NOT_TEST = [
	{
		"criterion": "AC1 Open the page",
		"result": "Could not test",
		"reason_kind": "agent_failure",
		"reason": "Stopped because the agent used all its tool calls before it finished.",
		"reason_detail": "tool-call limit reached",
	},
	{
		"criterion": "AC2 Save",
		"result": "Could not test",
		"reason": "The test site could not be set up.",
		"reason_kind": "environment",
	},
]


class TestComments(unittest.TestCase):
	def lines(self, overall, verdict=None, assignee="dev@example.com"):
		with patch.object(stop_reason, "frappe") as frappe:
			frappe.db.get_value.return_value = assignee
			frappe.utils.get_fullname.return_value = "Dana Developer"
			frappe.utils.escape_html.side_effect = lambda text: text
			return stop_reason.work_item_lines("ITEM-1", verdict or COULD_NOT_TEST, overall)

	def test_the_comment_names_the_assignee_the_reasons_and_one_next_step(self):
		text = self.lines("Could not test")
		self.assertIn("AC1: Stopped because the agent used all its tool calls", text)
		self.assertIn(
			"Dana Developer: Run the test again, and tell Kartik if it stops the same way twice.", text
		)

	def test_the_next_step_follows_reason_kind(self):
		env = [
			{"criterion": "AC1 x", "result": "Could not test", "reason": "r", "reason_kind": "environment"}
		]
		hand = [
			{"criterion": "AC1 x", "result": "Could not test", "reason": "r", "reason_kind": "not_testable"}
		]
		self.assertIn(
			"Fix the sandbox setup or the seed data, then run the test again.",
			self.lines("Could not test", env),
		)
		self.assertIn("Check the criterion by hand.", self.lines("Could not test", hand))

	def test_a_work_item_with_no_assignee_says_so(self):
		self.assertIn("The Work Item has no assignee: ", self.lines("Could not test", assignee=None))

	def test_a_verdict_that_needs_no_person_adds_nothing(self):
		self.assertEqual(self.lines("Pass"), "")
		self.assertEqual(self.lines("Fail"), "")

	def test_the_pr_comment_row_carries_reason_detail_and_says_it_in_words(self):
		frappe = MagicMock()
		frappe.get_all.return_value = []
		env = {
			"frappe": frappe,
			"instance": None,
			"result": {},
			"task_data": {"verdict": COULD_NOT_TEST[:1], "head_sha": "abc"},
		}
		exec(patched("Testing Agent: Prepare PR Comment"), env)
		entry = json.loads(env["result"]["comment_verdict_json"])[0]
		self.assertEqual(entry["reason_detail"], "tool-call limit reached")
		self.assertIn(
			"**Stopped because:** the agent used all its tool calls before it finished.",
			gh.render_comment("s", "r", [entry]),
		)

	def test_a_row_with_no_detail_gets_no_stopped_because_line(self):
		row_without = {"criterion": "AC1 x", "result": "Could not test", "reason": "r"}
		self.assertNotIn("Stopped because", gh.render_comment("s", "r", [row_without]))


class TestScoreboardCausesAreUnchanged(unittest.TestCase):
	def test_reason_detail_changes_no_cause(self):
		for kind, expected in (
			("agent_failure", "agent_error"),
			("not_testable", "not_testable_here"),
			("environment", "environment"),
		):
			plain = {"result": "Could not test", "reason": "r", "reason_kind": kind}
			self.assertEqual(
				scoreboard.cause_of({**plain, "reason_detail": "other"}), scoreboard.cause_of(plain)
			)
			self.assertEqual(scoreboard.cause_of(plain), expected)

	def test_a_lost_container_is_still_container_lost(self):
		entry = {
			"result": "Could not test",
			"reason": "r",
			"reason_kind": "agent_failure",
			"reason_detail": "sandbox container lost",
		}
		self.assertEqual(scoreboard.cause_of(entry, container_lost=True), "container_lost")

	def test_the_causes_are_the_same_six(self):
		self.assertEqual(
			scoreboard.CAUSES,
			("passed", "real_failure", "environment", "not_testable_here", "agent_error", "container_lost"),
		)


class TestPatch(unittest.TestCase):
	def test_every_script_is_patched_once_and_still_compiles(self):
		for name in SCRIPTS:
			with self.subTest(name):
				new = patched(name)
				compile(new, name, "exec")
				self.assertIsNone(p.edited(new, name))
				self.assertIsNone(p.edited("result = {}\n", name))

	def test_execute_writes_each_script_and_asks_for_the_approvals(self):
		store = {name: source(name) for name in SCRIPTS}
		with patch.object(p, "frappe") as frappe, patch.object(p, "_approve_imports") as approve:
			frappe.db.exists.side_effect = lambda doctype, name: name in store
			frappe.db.get_value.side_effect = lambda doctype, name, field: store[name]
			p.execute()
		self.assertEqual({call.args[1] for call in frappe.db.set_value.call_args_list}, set(SCRIPTS))
		approve.assert_called_once()

	def test_a_script_task_that_imports_the_module_is_approved_once(self):
		tasks = [
			("Label", "code", {}, "task_1", "Testing Agent: Compute Verdict"),
			("Other", "code", {}, "task_2", "Unrelated Script"),
		]
		with (
			patch.object(p, "frappe") as frappe,
			patch.object(p, "script_task_sources", return_value=tasks),
			patch.object(p, "inspect_script", return_value=[{"category": "import"}]),
			patch.object(p, "approve") as approve,
		):
			frappe.get_all.return_value = [row(process_name="Testing Agent", bpmn_xml="<x/>")]
			frappe.db.exists.return_value = False
			p._approve_imports()
			approve.assert_called_once_with(
				"Testing Agent", "task_1", "Label", "Testing Agent: Compute Verdict"
			)
			approve.reset_mock()
			frappe.db.exists.return_value = True
			p._approve_imports()
			approve.assert_not_called()


class RunRecords:
	"""Fake AI Agent Run and Agent Sandbox Run rows, answering get_all as the database would."""

	def __init__(self, ai=(), sandbox=(), head=None, base=None):
		self.ai, self.sandbox, self.head, self.base = list(ai), list(sandbox), head, base
		self.frappe = MagicMock()
		self.frappe.parse_json = json.loads
		self.frappe.get_all.side_effect = self.get_all
		self.frappe.db.get_value.return_value = "inst-1"

	def get_all(self, doctype, filters=None, **kwargs):
		filters = filters or {}
		if doctype == "AI Agent Run":
			checker = filters.get("bpmn_id") == "assertion_checker"
			return [
				r
				for r in self.ai
				if (r.bpmn_id == "assertion_checker") == checker and (checker or r.status == "Error")
			]
		action = filters.get("action")
		spec_results = {"run_specs": self.head, "run_specs_on_base": self.base}
		if action:
			return (
				[row(result=json.dumps({"results": spec_results[action]}))]
				if spec_results.get(action)
				else []
			)
		return self.sandbox

	def verdict(self):
		env = {
			"frappe": self.frappe,
			"instance": row(name="inst-1"),
			"result": {},
			"task_data": {
				"criteria": ["AC1 Open the page"],
				"criteria_triage": [{"id": "AC1", "label": "ui", "reason": ""}],
			},
		}
		with patch.object(stop_reason, "frappe", self.frappe):
			exec(patched("Testing Agent: Compute Verdict"), env)
		return env["result"]["verdict"][0]

	def no_report(self, label="Testing Agent"):
		with patch.object(stop_reason, "frappe", self.frappe):
			return stop_reason.no_report_text("A2A-1", label)


def ai_error(code, message="", step="test_sonnet"):
	return row(
		status="Error", error_code=code, error_message=message, bpmn_label="", bpmn_id=step, final_output=""
	)


def checker_rejecting(criterion):
	return row(
		status="Success",
		error_code=None,
		error_message=None,
		bpmn_label="",
		bpmn_id="assertion_checker",
		final_output=f"REJECTED | {criterion}: x | too vague",
	)


def sandbox_row(action, state="completed", error=""):
	return row(action=action, state=state, error_message=error)


SETUP = [sandbox_row("prepare_site"), sandbox_row("checkout_pr_head")]
SPEC = [*SETUP, sandbox_row("write_spec")]


class TestFromRunRecords(unittest.TestCase):
	"""One run per reason_detail, from the rows the sandbox and the engine leave behind to the verdict entry."""

	def detail(self, records):
		entry = records.verdict()
		self.assertEqual((entry["result"], entry["reason_kind"]), ("Could not test", "agent_failure"))
		return entry["reason_detail"]

	def test_the_tool_call_limit_was_reached(self):
		self.assertEqual(
			self.detail(RunRecords(ai=[ai_error("TURN_CAP_REACHED")], sandbox=SPEC)),
			"tool-call limit reached",
		)

	def test_the_model_timed_out(self):
		self.assertEqual(self.detail(RunRecords(ai=[ai_error("TIMEOUT")], sandbox=SPEC)), "model timed out")

	def test_the_assertion_checker_rejected_the_assertions_three_times(self):
		checker = [checker_rejecting("AC1")] * 3
		self.assertEqual(
			self.detail(RunRecords(ai=checker, sandbox=SETUP)), "assertions rejected three times"
		)

	def test_the_sandbox_container_was_lost(self):
		self.assertEqual(
			self.detail(RunRecords(sandbox=[*SETUP, sandbox_row("write_spec", "stale")])),
			"sandbox container lost",
		)
		self.assertEqual(
			self.detail(RunRecords(sandbox=[*SETUP, sandbox_row("run_specs", "timed_out")])),
			"sandbox container lost",
		)

	def test_no_spec_was_written(self):
		self.assertEqual(self.detail(RunRecords(sandbox=SETUP)), "no spec written")

	def test_the_spec_also_passes_on_the_base(self):
		passed = [{"criterion": "AC1", "status": "passed"}]
		self.assertEqual(
			self.detail(RunRecords(sandbox=SPEC, head=passed, base=passed)), "spec also passes on the base"
		)

	def test_a_stop_outside_the_list_is_other_with_the_raw_message(self):
		message = "write_spec failed twice in a row with the same error: test.setTimeout(240000) is longer than the 90000 ms a spec may take."
		records = RunRecords(ai=[ai_error("REPEATED_TOOL_ERROR", message)], sandbox=SPEC)
		entry = records.verdict()
		self.assertEqual(entry["reason_detail"], "other")
		self.assertIn("setTimeout(240000)", entry["reason"])

	def test_a_failed_prepare_site_is_environment_with_the_error_from_its_row(self):
		records = RunRecords(
			sandbox=[sandbox_row("prepare_site", "failed", "bench build failed: out of memory")]
		)
		entry = records.verdict()
		self.assertEqual((entry["reason_kind"], "reason_detail" in entry), ("environment", False))
		self.assertIn("out of memory", entry["reason"])

	def test_a_prepare_site_that_failed_and_was_retried_to_success_is_not_environment(self):
		retried = [
			sandbox_row("prepare_site", "failed", "flaky"),
			sandbox_row("prepare_site"),
			sandbox_row("checkout_pr_head"),
		]
		self.assertEqual(self.detail(RunRecords(sandbox=retried)), "no spec written")

	def test_a_failed_checkout_after_a_good_prepare_site_is_environment(self):
		failed = [sandbox_row("prepare_site"), sandbox_row("checkout_pr_head", "failed", "migrate failed")]
		entry = RunRecords(sandbox=failed).verdict()
		self.assertEqual(entry["reason_kind"], "environment")
		self.assertIn("migrate failed", entry["reason"])

	def test_the_no_report_text_comes_from_the_same_rows(self):
		text = RunRecords(ai=[ai_error("TURN_CAP_REACHED")], sandbox=SPEC).no_report()
		self.assertEqual(
			text,
			"The Testing Agent stopped after write_spec: the agent used all its tool calls before it finished.",
		)
		self.assertNotIn(FALLBACK, text)

	def test_a_run_with_no_rows_at_all_says_the_records_could_not_be_read(self):
		self.assertEqual(
			RunRecords().no_report("Dev Agent"), "The run records could not be read. Run id: inst-1."
		)


if __name__ == "__main__":
	unittest.main()

# Run by the Testing Agent acceptance suite.
