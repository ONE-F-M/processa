"""The Testing Agent's PR comment: one readable section per criterion, no flattening, and a size that fits GitHub."""

import unittest

from processa.processa_connectors.operations import github as gh

MARKER = "<!-- testing-agent run:r1 -->"


def passing(n, **extra):
	return {
		"criterion": f"AC{n} Given a page, When it opens, Then it shows the title",
		"result": "Pass",
		"evidence": "Passes.",
		**extra,
	}


class TestSections(unittest.TestCase):
	def test_the_first_line_and_a_table_of_only_the_id_and_the_result(self):
		body = gh.render_comment(
			"", "", [passing(1), {"criterion": "AC2 text", "result": "Fail", "evidence": "x"}]
		)
		self.assertEqual(body.splitlines()[0], "Acceptance test: 1 of 2 criteria passed")
		self.assertIn("| Criterion | Result |\n|---|---|\n| AC1 | Pass |\n| AC2 | Fail |", body)

	def test_each_criterion_has_its_own_section_with_the_full_criterion_checked_and_what_happened(self):
		long = "AC3 " + "the full text of the criterion " * 8  # about 250 characters, well over the old 120
		v = {
			"criterion": long,
			"result": "Pass",
			"checked": ["Title is shown (UI)", "Row count is 3 (API)"],
			"evidence": "Passes on the PR head.",
		}
		body = gh.render_comment("", "", [v])
		self.assertEqual(body.count("<details>"), 1)
		self.assertEqual(body.count("</details>"), 1)
		self.assertIn(long.strip(), body)
		self.assertIn("**Checked**\n\n- Title is shown (UI)\n- Row count is 3 (API)", body)
		self.assertIn("**What happened**\n\nPasses on the PR head.", body)

	def test_line_breaks_in_the_evidence_are_kept(self):
		body = gh.render_comment(
			"", "", [passing(1, evidence="Checked: title\nChecked: rows\n\nChecked: link")]
		)
		self.assertIn("Checked: title\nChecked: rows\n\nChecked: link", body)

	def test_the_evidence_and_the_reason_keep_at_least_1500_and_600_characters(self):
		body = gh.render_comment(
			"",
			"",
			[
				passing(1, evidence="e" * 1500),
				{"criterion": "AC2", "result": "Could not test", "reason": "r" * 600},
			],
		)
		self.assertIn("e" * 1500, body)
		self.assertIn("r" * 600, body)
		longer = gh.render_comment("", "", [passing(1, evidence="e" * 5000)])
		self.assertIn("e" * 1499 + "…", longer)
		self.assertNotIn("e" * 1501, longer)

	def test_a_fail_shows_the_failing_assertion_with_expected_and_received_in_a_code_block(self):
		failing = "expect(locator).toHaveText(expected)\n\nExpected: 'Leave'\nReceived: 'Leaves'"
		body = gh.render_comment(
			"",
			"",
			[
				{
					"criterion": "AC1 x",
					"result": "Fail",
					"evidence": "A spec failed.",
					"failing_assertion": failing,
				}
			],
		)
		self.assertIn("**Failing assertion**\n\n```\n" + failing + "\n```", body)

	def test_a_failing_assertion_that_contains_backticks_gets_a_longer_fence(self):
		failing = "Expected ```json``` got nothing"
		body = gh.render_comment(
			"", "", [{"criterion": "AC1", "result": "Fail", "failing_assertion": failing}]
		)
		self.assertIn("````\n" + failing + "\n````", body)

	def test_a_passing_criterion_does_not_show_a_failing_assertion(self):
		body = gh.render_comment("", "", [passing(1, failing_assertion="an earlier flaky failure")])
		self.assertNotIn("Failing assertion", body)

	def test_a_could_not_test_says_why_when_the_kind_is_known_and_still_renders_when_it_is_not(self):
		for kind, words in (
			("environment", "not ready"),
			("not_testable", "cannot be tested in the sandbox"),
			("agent_failure", "did not produce a check"),
		):
			body = gh.render_comment(
				"",
				"",
				[
					{
						"criterion": "AC1",
						"result": "Could not test",
						"reason": "No spec ran.",
						"reason_kind": kind,
					}
				],
			)
			self.assertIn("**Why it could not be tested:**", body)
			self.assertIn(words, body)
		plain = gh.render_comment(
			"", "", [{"criterion": "AC1", "result": "Could not test", "reason": "No spec ran."}]
		)
		self.assertNotIn("Why it could not be tested", plain)
		self.assertIn("No spec ran.", plain)

	def test_an_entry_with_none_of_the_new_fields_still_renders_with_its_video(self):
		body = gh.render_comment(
			"",
			"",
			[
				{
					"criterion": "AC1 x",
					"result": "Pass",
					"evidence": "ok",
					"video_url": "https://v.example/a.webm",
				}
			],
		)
		self.assertIn("**Video**\n\nhttps://v.example/a.webm\n", body)


class TestSafeText(unittest.TestCase):
	def test_evidence_cannot_close_the_section_or_start_a_tag(self):
		body = gh.render_comment("", "", [passing(1, evidence="</details><script>x()</script>")])
		self.assertEqual(body.count("</details>"), 1)
		self.assertNotIn("<script>", body)

	def test_an_at_name_in_model_text_cannot_notify_anyone(self):
		body = gh.render_comment("", "", [passing(1, evidence="ping @some-user about it; a@b.com stays")])
		self.assertNotIn("@some-user", body)
		self.assertIn("@​some-user", body)
		self.assertIn("a@b.com", body)


class TestSize(unittest.TestCase):
	def test_a_long_comment_is_shortened_longest_section_first_and_says_so(self):
		rows = [passing(i, evidence="x" * 1500) for i in range(60)] + [
			passing(99, evidence="y" * 1500, checked="z" * 800)
		]
		body = gh.render_comment("", "", rows, "r1")
		self.assertLessEqual(len(body), gh.MAX_BODY)
		self.assertEqual(body.count("<details>"), 61)  # no criterion loses its section
		self.assertIn("sections shortened to fit GitHub's comment size limit", body)
		self.assertTrue(body.endswith(MARKER))

	def test_a_comment_that_fits_is_not_shortened(self):
		body = gh.render_comment("", "", [passing(i) for i in range(12)], "r1")
		self.assertNotIn("shortened", body)

	def test_even_far_too_many_criteria_stay_under_the_limit_and_keep_the_marker_so_a_rerun_edits_it(self):
		body = gh.render_comment("", "", [passing(i, evidence="x" * 1500) for i in range(400)], "r1")
		self.assertLessEqual(len(body), gh.MAX_BODY)
		self.assertTrue(body.endswith(MARKER))


if __name__ == "__main__":
	unittest.main()
