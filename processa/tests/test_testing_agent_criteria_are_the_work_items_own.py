"""The Testing Agent's criteria are the Work Item's own, one to one, and the run says so.

The Work Items here are modelled on real ones: the twelve-criterion list and the nested sub-points are written the way a
Work Item's criteria are, and the free-text one is the description part of one_fm pull request 7520.
"""

import json
import unittest
from unittest.mock import MagicMock

from processa.patches.v1_0 import testing_agent_criteria_are_the_work_items_own as p
from processa.tests.test_prepare_pr_comment_passes_verdict_fields import STAGING as COMMENT_SCRIPT
from processa.tests.test_verdict_evidence_names_the_assertion import PRODUCTION as VERDICT_SCRIPT
from processa.tests.test_verdict_evidence_names_the_assertion import run as run_verdict

# Testing Agent: Read Instruction as it stood when the map was built; the patch is tried against this text.
READ_INSTRUCTION = r'''# Testing Agent - read the A2A Task's instruction and fix the values the later steps share.
import re

payload = frappe.parse_json(doc.request_payload or "{}") or {}
instruction = (payload.get("instruction") or "").strip()
pr_url = (payload.get("pr_url") or "").strip()
work_item = (payload.get("work_item") or "").strip()

# One criterion per AC block: the "AC<n>" line plus the Given/When/Then lines under it, in the reporter's words.
criteria = []
_current = None
for _line in (l.strip() for l in instruction.splitlines()):
    if re.match(r"^AC\s*\d+\b", _line, re.I):
        _current = [_line]
        criteria.append(_current)
    elif _current is not None and re.match(r"^(Given|When|Then|And)\b", _line, re.I):
        _current.append(_line)
    elif not _line:
        _current = None
criteria = [" | ".join(c) for c in criteria]
result["pr_url"] = pr_url
result["work_item"] = work_item
result["criteria"] = criteria
result["criteria_count"] = len(criteria)
'''

TWELVE_TEXT = [
	"A supervisor sees every open shipment on the schedule page.",
	"Filtering by site shows only that site's shipments.",
	"Filtering by date shows only shipments that day.",
	"A shipment without a driver is shown in red.",
	"Assigning a driver turns the row green.",
	"The manifest lists each employee once.",
	"Removing an employee updates the headcount.",
	"The seat limit is never exceeded.",
	"A relieved employee shows the reliever's name.",
	"The relief dates are shown on the seat.",
	"After the relief ends the original employee is back.",
	"Printing the manifest keeps the same order.",
]
TWELVE = "<p><b>Acceptance criteria</b></p><ol>" + "".join(f"<li>{t}</li>" for t in TWELVE_TEXT) + "</ol>"

# Three points inside one criterion, as nested bullets.
THREE_POINTS = (
	"<p>Acceptance criteria</p><ul>"
	"<li>The driver's manifest opens from the schedule.</li>"
	"<li>Each seat shows three things<ul><li>the employee's name</li><li>the dates of the relief</li><li>who they replace</li></ul></li>"
	"<li>Headcount stays the same.</li></ul>"
)

# one_fm pull request 7520: the description, with the criteria lines taken out. Free text, no list of criteria.
FREE_TEXT = """<p>Front-end part. Labels and both names on the seat.</p>
<p>transportation_schedule.js:</p>
<ul><li>empRelieverTitle no longer prints the word Leave. It shows the dates from empReliefDates.</li>
<li>New empCoveringLine(e) returns the covered person's name plus the dates.</li>
<li>Both chip templates now have the covering line.</li></ul>
<p>Not verified: I did not view either screen in a browser.</p>"""

# The same pull request's criteria as plain AC lines, with Given/When/Then under one of them.
PLAIN_AC = (
	"Acceptance criteria from the reporter:\n"
	"AC1. The reliever takes the absent employee's seat on the same card; no additional card for the reliever.\n"
	"AC2. When I look at that seat I can see both names and the dates the relief covers.\n"
	"Given two absences on one card\nWhen I open the card\nThen each seat shows its own pair of names\n\n"
	"AC3. Headcount stays the same and the seat limit is not exceeded.\n"
	"AC4. (HELD, do not build.)\n"
)

ORCHESTRATOR_LIST = "Criteria:\nAC1 Open the schedule page\nAC2 Filtering works\nAC3 The seat is right\n"


def read(description, instruction="", work_item="work-item-1"):
	script = p.read_instruction(READ_INSTRUCTION)
	frappe = MagicMock()
	frappe.parse_json = json.loads
	frappe.db.get_value.return_value = description
	result = {}
	doc = MagicMock(request_payload=json.dumps({"instruction": instruction, "work_item": work_item, "pr_url": "u"}))
	exec(script, {"frappe": frappe, "doc": doc, "result": result})
	return result


class TestWorkItemCriteria(unittest.TestCase):
	def test_twelve_criteria_come_through_as_twelve_in_order_and_wording(self):
		merged = "AC1 Schedule page lists shipments and filters\nAC2 Manifest\nAC3 Open the page\nAC4 Seats\nAC5 Relief\n"
		out = read(TWELVE, merged)
		self.assertEqual(len(out["criteria"]), 12)
		for i, (got, wanted) in enumerate(zip(out["criteria"], TWELVE_TEXT, strict=True), 1):
			self.assertEqual(got, f"AC{i} {wanted}")
		self.assertEqual(out["criteria_source"], "work_item")

	def test_a_count_mismatch_with_the_orchestrators_list_is_flagged_and_the_work_items_list_wins(self):
		out = read(TWELVE, "AC1 merged\nAC2 merged\nAC3 added: open the page\n")
		self.assertEqual(out["criteria_check"], {"work_item_count": 12, "orchestrator_count": 3, "mismatch": True})
		self.assertEqual(len(out["criteria"]), 12)

	def test_no_mismatch_when_the_orchestrator_copied_the_list(self):
		copied = "".join(f"AC{i} {t}\n" for i, t in enumerate(TWELVE_TEXT, 1))
		self.assertFalse(read(TWELVE, copied)["criteria_check"]["mismatch"])

	def test_three_points_in_one_criterion_are_one_criterion_with_sub_checks(self):
		out = read(THREE_POINTS)
		self.assertEqual(len(out["criteria"]), 3)
		self.assertEqual(
			out["criteria"][1],
			"AC2 Each seat shows three things | AC2.1 the employee's name | AC2.2 the dates of the relief | AC2.3 who they replace",
		)
		self.assertEqual(out["criteria"][2], "AC3 Headcount stays the same.")

	def test_plain_ac_lines_keep_their_given_when_then_and_the_held_one_stays(self):
		out = read(PLAIN_AC)
		self.assertEqual(len(out["criteria"]), 4)
		self.assertIn("AC2 When I look at that seat", out["criteria"][1])
		self.assertTrue(out["criteria"][1].endswith("| Then each seat shows its own pair of names"))
		self.assertEqual(out["criteria"][3], "AC4 (HELD, do not build.)")

	def test_free_text_has_no_criteria_of_its_own_so_the_orchestrators_list_is_used_and_marked_derived(self):
		out = read(FREE_TEXT, ORCHESTRATOR_LIST)
		self.assertEqual(out["criteria_source"], "derived")
		self.assertEqual(len(out["criteria"]), 3)
		self.assertFalse(out["criteria_check"]["mismatch"])

	def test_a_sub_point_line_in_the_instruction_is_not_a_criterion_of_its_own(self):
		out = read(FREE_TEXT, "AC1 Seats\nAC1.1 name\nAC1.2 dates\nAC2 Headcount\n")
		self.assertEqual(len(out["criteria"]), 2)

	def test_no_work_item_falls_back_to_the_instruction_unmarked(self):
		out = read("", ORCHESTRATOR_LIST, work_item="")
		self.assertEqual(out["criteria_source"], "instruction")
		self.assertEqual(len(out["criteria"]), 3)


class TestVerdictKeepsEveryCriterion(unittest.TestCase):
	"""Compute Verdict is not changed; these show it already holds the rules the new list relies on."""

	CRITERIA = [f"AC{i} {t}" for i, t in enumerate(TWELVE_TEXT, 1)]

	def test_a_criterion_with_no_spec_stays_in_the_list_and_the_count_stays_twelve(self):
		out = run_verdict(VERDICT_SCRIPT, self.CRITERIA, [{"criterion": "AC1", "status": "passed"}])
		self.assertEqual([v["criterion"] for v in out["verdict"]], self.CRITERIA)
		self.assertEqual(out["criteria_total"], 12)

	def test_a_criterion_passes_only_when_all_its_sub_checks_pass(self):
		two = ["AC2 Each seat shows two things | AC2.1 name | AC2.2 dates"]
		both = [{"criterion": "AC2", "status": "passed"}, {"criterion": "AC2", "status": "passed"}]
		one_fails = [{"criterion": "AC2", "status": "passed"}, {"criterion": "AC2", "status": "failed", "failing_assertion": "AC2.2 dates"}]
		self.assertEqual(run_verdict(VERDICT_SCRIPT, two, both)["verdict"][0]["result"], "Pass")
		failed = run_verdict(VERDICT_SCRIPT, two, one_fails)["verdict"][0]
		self.assertEqual((failed["result"], failed["reason"]), ("Fail", "AC2.2 dates"))

	def test_a_criterion_that_cannot_be_tested_stays_with_its_reason(self):
		skipped = [{"criterion": "AC1", "status": "could_not_test", "reason": "cannot be tested here: unit test only: no page"}]
		row = run_verdict(VERDICT_SCRIPT, self.CRITERIA[:1], skipped)["verdict"][0]
		self.assertEqual(row["result"], "Could not test")
		self.assertIn("unit test only", row["reason"])


class TestPatches(unittest.TestCase):
	def test_orchestrator_bullet_is_replaced_once_and_nothing_else_changes(self):
		prompt = "Rules:\n" + p.OLD_BULLET + "\n- Another rule.\n"
		new = p.orchestrator_prompt(prompt)
		self.assertEqual(new, "Rules:\n" + p.NEW_BULLET + "\n- Another rule.\n")
		self.assertIsNone(p.orchestrator_prompt(new))
		self.assertIsNone(p.orchestrator_prompt("Rules:\n- edited by hand\n"))

	def test_read_instruction_is_patched_once_and_still_compiles(self):
		new = p.read_instruction(READ_INSTRUCTION)
		compile(new, "read_instruction", "exec")
		self.assertIsNone(p.read_instruction(new))
		self.assertIsNone(p.read_instruction("criteria = []\n"))

	def test_testing_prompt_gets_step_5c_before_step_6(self):
		prompt = "5. write_spec.\n6. Tag a test @ui.\n7. run_specs.\n"
		new = p.testing_prompt(prompt)
		self.assertIn("5c. The criteria in your instruction", new)
		self.assertEqual(new.replace(p.STEP, ""), prompt)
		self.assertIsNone(p.testing_prompt(new))
		self.assertIsNone(p.testing_prompt("7. run_specs.\n"))

	def test_the_pr_comment_says_derived_and_says_a_count_mismatch(self):
		script = p.pr_comment(COMMENT_SCRIPT)
		self.assertIsNone(p.pr_comment(script))

		def summary(**task):
			result = {}
			env = {"instance": None, "frappe": MagicMock(), "result": result, "task_data": {"verdict": [], "head_sha": "abcdef123456", **task}}
			exec(script, env)
			return result["comment_summary"]

		self.assertNotIn("derived", summary())
		self.assertIn("derived from its free text", summary(criteria_source="derived"))
		text = summary(criteria_check={"mismatch": True, "orchestrator_count": 3, "work_item_count": 12})
		self.assertIn("had 3 criteria but the Work Item has 12", text)

	def test_execute_writes_only_changed_records(self):
		store = {
			("AI Agent Configuration", "Orchestrator Agent", "system_prompt"): "x\n" + p.OLD_BULLET + "\n",
			("AI Agent Configuration", "Testing Agent - Sonnet", "system_prompt"): "5. a\n6. Tag a test @ui\n",
			("Server Script", p.READ_INSTRUCTION, "script"): READ_INSTRUCTION,
			("Server Script", p.COMMENT, "script"): COMMENT_SCRIPT,
		}
		with unittest.mock.patch.object(p, "frappe") as frappe:
			frappe.db.exists.side_effect = lambda doctype, name: (doctype, name) in {(k[0], k[1]) for k in store}
			frappe.db.get_value.side_effect = lambda doctype, name, field: store[(doctype, name, field)]
			p.execute()
		written = {call.args[:3] for call in frappe.db.set_value.call_args_list}
		self.assertEqual(written, set(store))


if __name__ == "__main__":
	unittest.main()
