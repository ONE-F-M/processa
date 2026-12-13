"""Read Instruction numbers the Given/When/Then blocks under Acceptance Criteria, not the bullets under the next heading. Plain unittest: the criteria reader runs on its own."""

import os
import re
import unittest

from processa.patches.v1_0 import testing_agent_reads_given_when_then_criteria as patch_

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")
START, END = "_AC = re.compile", "_own = _own_criteria("

GWT_WITH_NOTES = (
	"Current working:<br>_run_tests returns a pass.<br>"
	"Acceptance Criteria:<br>"
	"Given a run with no matching test file<br>When run_tests runs<br>Then the status is not run<br>And the message says so<br>"
	"Given a not run result<br>When the PR is opened<br>Then the body says none ran<br>"
	"Notes:<br>* Repo agent-sandbox, file dev_agent_server.py<br>* The PR still opens.<br>* Not a UI change."
)


def stored_script():
	with open(os.path.join(HERE, "read_instruction.py.txt")) as fh:
		return fh.read()


def own_criteria(script, html):
	"""What _own_criteria returns for a Work Item description, from the part of the script that defines it."""
	scope = {"re": re}
	exec(script[script.index(START):script.index(END)], scope)
	return scope["_own_criteria"](html)


class TestReadingTheCriteria(unittest.TestCase):
	def setUp(self):
		self.old = stored_script()
		self.new = patch_.script(self.old)

	def test_the_script_before_the_patch_numbers_the_notes_bullets(self):
		found = own_criteria(self.old, GWT_WITH_NOTES)
		self.assertEqual(len(found), 3)
		self.assertTrue(found[0].startswith("AC1 Repo agent-sandbox"))

	def test_given_when_then_blocks_are_the_criteria(self):
		found = own_criteria(self.new, GWT_WITH_NOTES)
		self.assertEqual(found, [
			"AC1 Given a run with no matching test file | When run_tests runs | Then the status is not run | And the message says so",
			"AC2 Given a not run result | When the PR is opened | Then the body says none ran",
		])

	def test_bulleted_criteria_stop_at_the_next_heading(self):
		html = "Acceptance Criteria:<br>- It saves<br>- It loads<br>Notes:<br>- A note<br>- Another note"
		self.assertEqual(own_criteria(self.new, html), ["AC1 It saves", "AC2 It loads"])

	def test_numbered_ac_lines_are_read_as_before(self):
		html = "AC1: It saves<br>Given a form<br>When saved<br>Then stored<br><br>AC2: It loads"
		self.assertEqual(own_criteria(self.new, html), own_criteria(self.old, html))

	def test_no_acceptance_criteria_heading_gives_none(self):
		self.assertEqual(own_criteria(self.new, "Notes:<br>* just a note"), [])

	def test_a_heading_with_neither_blocks_nor_bullets_gives_none(self):
		self.assertEqual(own_criteria(self.new, "Acceptance Criteria:<br>It should work.<br>Notes:<br>- a note"), [])


class TestThePatch(unittest.TestCase):
	def test_it_changes_the_script_once_and_leaves_a_changed_one_alone(self):
		new = patch_.script(stored_script())
		self.assertIsNotNone(new)
		compile(new, "script", "exec")
		self.assertIsNone(patch_.script(new))
		self.assertIsNone(patch_.script(""))
		self.assertIsNone(patch_.script(None))
		self.assertIsNone(patch_.script("edited by hand"))

# Run by the Testing Agent acceptance suite.
