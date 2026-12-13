"""The Testing Agent numbers its criteria as the coding agent did, or says it numbered them itself."""

import json
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.agents_sandbox import criteria
from processa.patches.v1_0 import testing_agent_criteria_are_the_work_items_own as earlier
from processa.patches.v1_0 import testing_agent_uses_the_coding_agents_criteria as p
from processa.tests.test_prepare_pr_comment_passes_verdict_fields import STAGING as COMMENT_SCRIPT
from processa.tests.test_testing_agent_criteria_are_the_work_items_own import READ_INSTRUCTION, TWELVE

CODER_INSTRUCTION = (
	"Fix the schedule page.\n\n"
	"AC1: Given a supervisor, when the schedule opens, then every shipment is listed. (Read the diff.)\n"
	"AC2: Filtering by site shows only that site. (Needs a running site.)\n"
	"AC3: A unit test covers the seat limit.\n"
)
STAGED_READ = earlier.read_instruction(READ_INSTRUCTION)
STAGED_COMMENT = earlier.pr_comment(COMMENT_SCRIPT)


def read(delegations, description="", instruction="", work_item="ITEM-1"):
	"""Run the patched Read Instruction; delegations maps an A2A Task name to its raw request_payload, newest first."""
	frappe = MagicMock()
	frappe.parse_json = json.loads
	frappe.get_all.return_value = [SimpleNamespace(a2a_task=name) for name in delegations]
	frappe.db.get_value.side_effect = lambda doctype, name, field: delegations[name] if doctype == "A2A Task" else description
	result = {}
	doc = MagicMock(request_payload=json.dumps({"instruction": instruction, "work_item": work_item, "pr_url": "u"}))
	exec(p.read_instruction(STAGED_READ), {"frappe": frappe, "doc": doc, "result": result})
	return result, frappe


def payload(text):
	return json.dumps({"instruction": text})


class TestCriteriaFromTheCodingAgent(unittest.TestCase):
	def test_numbered_instruction_gives_the_same_ids_and_wording_as_the_evidence_table(self):
		out, _ = read({"A2A-1": payload(CODER_INSTRUCTION)}, description=TWELVE)
		with patch.object(criteria.ops, "a2a_instruction", return_value=CODER_INSTRUCTION):
			instance = SimpleNamespace(context_doctype="A2A Task", context_docname="A2A-1")
			expected = [f"{c['id']} {c['text']}" for c in criteria.criteria_for(instance)]
		self.assertEqual(len(expected), 3)
		self.assertEqual(out["criteria"], expected)
		self.assertEqual(out["criteria_source"], "coding_agent")
		self.assertGreater(out["criteria_count"], 0)

	def test_it_beats_the_work_items_own_list_and_raises_no_mismatch_flag(self):
		out, _ = read({"A2A-1": payload(CODER_INSTRUCTION)}, description=TWELVE)
		self.assertEqual(len(out["criteria"]), 3)
		self.assertFalse(out["criteria_check"]["mismatch"])

	def test_the_newest_delegation_with_criteria_is_used_and_testing_agents_are_excluded(self):
		out, frappe = read({"A2A-2": payload("No criteria here."), "A2A-1": payload(CODER_INSTRUCTION)})
		self.assertEqual(out["criteria_source"], "coding_agent")
		kwargs = frappe.get_all.call_args.kwargs
		self.assertEqual(kwargs["filters"]["worker_agent"], ["not like", "Testing Agent%"])
		self.assertEqual(kwargs["order_by"], "creation desc")

	def test_coding_instruction_without_numbered_criteria_keeps_todays_path(self):
		out, _ = read({"A2A-1": payload("Fix it.")}, description=TWELVE)
		self.assertEqual((out["criteria_source"], len(out["criteria"]), out["criteria_note"]), ("work_item", 12, ""))

	def test_work_item_built_by_a_person_keeps_todays_path(self):
		out, _ = read({}, description="<p>Free text only.</p>")
		self.assertEqual((out["criteria_source"], out["criteria"], out["criteria_note"]), ("derived", [], ""))
		self.assertEqual(out["criteria_count"], 0)

	def test_unreadable_instruction_falls_back_and_is_noted(self):
		out, _ = read({"A2A-1": "{not json"}, description=TWELVE)
		self.assertEqual((out["criteria_source"], len(out["criteria"])), ("work_item", 12))
		self.assertEqual(out["criteria_note"], "coding_agent_unreadable")

	def test_an_older_readable_delegation_wins_over_a_newer_unreadable_one(self):
		out, _ = read({"A2A-2": "{not json", "A2A-1": payload(CODER_INSTRUCTION)})
		self.assertEqual((out["criteria_source"], out["criteria_note"]), ("coding_agent", ""))

	def test_no_work_item_does_not_look_anything_up(self):
		out, frappe = read({}, instruction="AC1 One\n", work_item="")
		frappe.get_all.assert_not_called()
		self.assertEqual(out["criteria_source"], "instruction")

	def test_the_scripts_pattern_is_criteria_pys_pattern(self):
		script_pattern = p.READ_NEW.split('re.compile(r"', 1)[1].split('", re.M)', 1)[0].replace("\\\\", "\\")
		self.assertEqual(script_pattern, criteria.CRITERION.pattern)
		self.assertEqual(re.compile(script_pattern, re.M).findall(CODER_INSTRUCTION), criteria.CRITERION.findall(CODER_INSTRUCTION))


class TestPrComment(unittest.TestCase):
	def summary(self, **task):
		result = {}
		env = {"instance": None, "frappe": MagicMock(), "result": result, "task_data": {"verdict": [], "head_sha": "abcdef123456", **task}}
		exec(p.pr_comment(STAGED_COMMENT), env)
		return result["comment_summary"]

	def test_it_says_the_numbering_is_the_coding_agents(self):
		self.assertIn("numbered as in the coding agent's evidence table", self.summary(criteria_source="coding_agent"))

	def test_it_says_the_testing_agent_numbered_them_when_the_instruction_was_unreadable(self):
		text = self.summary(criteria_source="work_item", criteria_note="coding_agent_unreadable")
		self.assertIn("could not be read, so the Testing Agent numbered the criteria", text)

	def test_it_adds_nothing_for_an_ordinary_run(self):
		self.assertNotIn("coding agent", self.summary(criteria_source="work_item", criteria_note=""))


class TestPatches(unittest.TestCase):
	def test_read_instruction_is_patched_once_and_still_compiles(self):
		new = p.read_instruction(STAGED_READ)
		compile(new, "read_instruction", "exec")
		self.assertIsNone(p.read_instruction(new))
		self.assertIsNone(p.read_instruction("criteria = []\n"))

	def test_pr_comment_is_patched_once(self):
		new = p.pr_comment(STAGED_COMMENT)
		self.assertIsNone(p.pr_comment(new))
		self.assertIsNone(p.pr_comment("result = {}\n"))

	def test_execute_writes_both_scripts(self):
		store = {
			("Server Script", p.READ_INSTRUCTION, "script"): STAGED_READ,
			("Server Script", p.COMMENT, "script"): STAGED_COMMENT,
		}
		with patch.object(p, "frappe") as frappe:
			frappe.db.exists.return_value = True
			frappe.db.get_value.side_effect = lambda doctype, name, field: store[(doctype, name, field)]
			p.execute()
		self.assertEqual({call.args[:3] for call in frappe.db.set_value.call_args_list}, set(store))


if __name__ == "__main__":
	unittest.main()

# Run by the Testing Agent acceptance suite.
