"""The Testing Agent's prompt tells it to skip for missing data; nothing else in the prompt changes."""

import unittest
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import testing_agent_skips_for_missing_data as p

PROMPT = (
	"HOW TO TEST\n"
	"5. write_spec once per criterion.\n"
	"6. Tag a test @ui when it is about what a person sees.\n"
	"7. run_specs.\n"
)
AFTER = p.patched(PROMPT)


class TestPrompt(unittest.TestCase):
	def test_step_5a_is_added_between_5_and_6_and_nothing_else_changes(self):
		self.assertIn("5. write_spec once per criterion.\n5a. If the data", AFTER)
		self.assertIn("never for an assertion that failed.\n6. Tag a test @ui", AFTER)
		self.assertEqual(AFTER.replace(p.STEP, ""), PROMPT)

	def test_the_skip_wording_matches_what_the_sandbox_reads(self):
		self.assertIn("test.skip(!row, 'environment: <what is missing>')", AFTER)

	def test_it_does_nothing_twice_or_when_the_anchor_is_missing_or_repeated(self):
		self.assertIsNone(p.patched(AFTER))
		self.assertIsNone(p.patched("5. write_spec\n7. run_specs.\n"))
		self.assertIsNone(p.patched(PROMPT + PROMPT))
		self.assertIsNone(p.patched(""))
		self.assertIsNone(p.patched(None))


class TestPatch(unittest.TestCase):
	def run_patch(self, prompts, existing=True):
		docs = {name: MagicMock(system_prompt=text) for name, text in prompts.items()}
		with patch.object(p, "frappe") as frappe:
			frappe.db.exists.return_value = existing
			frappe.get_doc.side_effect = lambda _doctype, name: docs[name]
			p.execute()
		return docs

	def test_both_records_are_updated_and_saved(self):
		docs = self.run_patch({"Testing Agent - Sonnet": PROMPT, "Testing Agent Opus": PROMPT})
		for doc in docs.values():
			self.assertEqual(doc.system_prompt, AFTER)
			doc.save.assert_called_once_with(ignore_permissions=True)  # test fixture, no user session

	def test_a_record_that_already_has_the_step_or_was_edited_is_not_saved(self):
		docs = self.run_patch({"Testing Agent - Sonnet": AFTER, "Testing Agent Opus": "edited by hand"})
		for doc in docs.values():
			doc.save.assert_not_called()

	def test_a_missing_record_is_skipped(self):
		self.run_patch({}, existing=False)


if __name__ == "__main__":
	unittest.main()
