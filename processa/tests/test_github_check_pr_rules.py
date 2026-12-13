"""check_pr_rules: the six starter triggers on added lines, the file with no patch, the change no rule covers, and the comment section."""

from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import seed_github_connector as seed
from processa.processa_connectors.operations import github as gh
from processa.processa_connectors.operations import github_rules as rules

PR = "https://github.com/ONE-F-M/processa/pull/1493"
SQL = "frappe.db." + "sql("
PERMS = "ignore_permissions" + "=True"
VERDICT = [{"criterion": "AC1 | Given a | Then b", "result": "Pass", "evidence": "ok"}]


def _patch(*added, start=10):
	"""A one-hunk patch whose first added line is line `start`: a context line, the added lines, then a removed line."""
	return f"@@ -1,2 +{start - 1},{1 + len(added)} @@\n context\n" + "\n".join(f"+{line}" for line in added) + "\n-old line"


def _file(name, added=(), status="modified", **extra):
	return {"filename": name, "status": status, "patch": _patch(*added), "changes": len(added) + 1, **extra}


def _check(files):
	pages = [files[i : i + rules.PAGE_SIZE] for i in range(0, len(files), rules.PAGE_SIZE)] or [[]]
	with patch.object(gh, "_token", return_value="t"), patch.object(gh, "_call", side_effect=pages) as call:
		out = rules.check_pr_rules({"pr_url": PR}, {})
	return json.loads(out["rule_checks"]), out, call


def _hits(files):
	return [(h["rule"], h["file"], h["line"]) for h in _check(files)[0]["hits"]]


class TestTriggers(FrappeTestCase):
	def test_d1_d5_and_d3_in_a_python_file_are_listed_with_file_and_line(self):
		files = [_file("a/api.py", ["x = 1", SQL + "'select 1')", "frappe.db.commit()", "doc.insert(" + PERMS + ")"])]
		self.assertEqual(_hits(files), [("D1", "a/api.py", 11), ("D5", "a/api.py", 12), ("D3", "a/api.py", 13)])

	def test_e7_is_listed_for_console_log_and_debugger_in_js_and_vue_but_not_in_python(self):
		files = [_file("a/x.js", ["console.log(1)"]), _file("a/Y.vue", ["x", "debugger"]), _file("a/z.py", ["console.log(1)"])]
		self.assertEqual(_hits(files), [("E7", "a/x.js", 10), ("E7", "a/Y.vue", 11)])

	def test_b9_a_deleted_test_file_is_listed(self):
		gone = {"filename": "p/tests/test_a.py", "status": "removed", "patch": "@@ -1,1 +0,0 @@\n-def test_a(): pass", "changes": 1}
		self.assertEqual(_hits([gone]), [("B9", "p/tests/test_a.py", None)])
		self.assertEqual(_check([gone])[0]["hits"][0]["text"], "test file deleted")

	def test_b9_an_added_skip_marker_noqa_or_eslint_disable_is_listed(self):
		files = [
			_file("p/tests/test_a.py", ["@unittest.skip('x')", "x = 1  # noqa: E501"]),
			_file("p/b.py", ["import os  # noqa"]),
			_file("p/c.test.js", ["it.skip('x', () => {})"]),
			_file("p/d.js", ["// eslint-disable-next-line no-console"]),
		]
		self.assertEqual(
			_hits(files),
			[("B9", "p/tests/test_a.py", 10), ("B9", "p/tests/test_a.py", 11), ("B9", "p/b.py", 10), ("B9", "p/c.test.js", 10), ("B9", "p/d.js", 10)],
		)

	def test_a_removed_line_and_a_context_line_are_not_hits(self):
		patch_text = "@@ -3,3 +3,2 @@\n frappe.db.commit()\n-" + SQL + "'x')\n+ok = 1"
		files = [{"filename": "a.py", "status": "modified", "patch": patch_text, "changes": 2}]
		self.assertEqual(_hits(files), [])

	def test_added_lines_are_numbered_across_two_hunks(self):
		two = "@@ -1,1 +1,2 @@\n a\n+b\n@@ -20,1 +21,2 @@\n c\n+frappe.db.commit()"
		self.assertEqual(_hits([{"filename": "a.py", "status": "modified", "patch": two, "changes": 2}]), [("D5", "a.py", 22)])


class TestCoverage(FrappeTestCase):
	def test_a_change_no_trigger_covers_says_so_and_runs_no_check(self):
		checks, _out, _call = _check([_file("README.md", [SQL]), _file("a.json", ["x"])])
		self.assertEqual((checks["applied"], checks["hits"]), (False, []))
		self.assertIn("No rule check applied to this change.", gh.render_comment("", "", VERDICT, "", checks))

	def test_a_covered_file_with_no_hit_is_applied_with_no_hits(self):
		checks = _check([_file("a.py", ["x = 1"])])[0]
		self.assertEqual((checks["applied"], checks["hits"], checks["not_checked"]), (True, [], []))
		self.assertIn("No rule hits in the changed lines.", gh.render_comment("", "", VERDICT, "", checks))

	def test_a_file_github_sent_no_patch_for_is_named_as_not_checked(self):
		big = {"filename": "big/api.py", "status": "modified", "changes": 4000}
		renamed = {"filename": "moved.py", "status": "renamed", "changes": 0}
		checks = _check([big, renamed, _file("a.py", ["frappe.db.commit()"])])[0]
		self.assertEqual(checks["not_checked"], ["big/api.py"])
		self.assertEqual([h["rule"] for h in checks["hits"]], ["D5"])
		self.assertIn("Not checked, GitHub returned no patch text: big/api.py", gh.render_comment("", "", VERDICT, "", checks))

	def test_every_page_is_read_and_a_full_last_page_is_reported_as_unread(self):
		full = [_file(f"f{i}.md") for i in range(rules.PAGE_SIZE)]
		with patch.object(gh, "_token", return_value="t"), patch.object(gh, "_call", return_value=full) as call:
			out = rules.check_pr_rules({"pr_url": PR}, {})
		self.assertEqual(call.call_count, rules.MAX_PAGES)
		self.assertTrue(json.loads(out["rule_checks"])["files_unread"])
		two_pages = _check([_file(f"f{i}.md") for i in range(rules.PAGE_SIZE)] + [_file("late.py", ["frappe.db.commit()"])])
		self.assertEqual(two_pages[2].call_count, 2)
		self.assertEqual(two_pages[0]["hits"][0]["file"], "late.py")

	def test_a_pull_request_of_another_owner_is_refused_before_any_call(self):
		with patch.object(gh, "_call") as call, self.assertRaises(gh.GitHubCommentError):
			rules.check_pr_rules({"pr_url": "https://github.com/someone/else/pull/1"}, {})
		call.assert_not_called()


class TestComment(FrappeTestCase):
	def _checks(self, **extra):
		return {"applied": True, "hits": [{"rule": "D1", "file": "a/api.py", "line": 12, "text": SQL + "'x')"}], "hit_count": 1, "not_checked": [], "files_unread": False, **extra}

	def test_hits_are_listed_under_rule_checks_with_rule_file_and_line(self):
		body = gh.render_comment("", "", VERDICT, "", self._checks())
		self.assertIn("**Rule checks** (advisory", body)
		self.assertIn("- D1 a/api.py:12 - " + SQL + "'x')", body)

	def test_a_deleted_test_file_has_no_line_number(self):
		hit = {"rule": "B9", "file": "t/test_a.py", "line": None, "text": "test file deleted"}
		self.assertIn("- B9 t/test_a.py - test file deleted", gh.render_comment("", "", VERDICT, "", self._checks(hits=[hit])))

	def test_hits_past_the_shown_limit_are_counted_not_listed(self):
		hits = [{"rule": "E7", "file": f"{i}.js", "line": 1, "text": "console.log"} for i in range(gh.RULE_HITS_SHOWN + 5)]
		body = gh.render_comment("", "", VERDICT, "", self._checks(hits=hits, hit_count=len(hits) + 20))
		self.assertIn("- 25 more hits not listed", body)

	def test_without_rule_checks_the_comment_has_no_section(self):
		self.assertNotIn("Rule checks", gh.render_comment("", "", VERDICT, ""))

	def test_hits_do_not_change_the_result_lines(self):
		plain = gh.render_comment("s", "r", VERDICT, "run-1").splitlines()
		with_hits = gh.render_comment("s", "r", VERDICT, "run-1", self._checks()).splitlines()
		self.assertEqual(plain[0], with_hits[0])
		self.assertEqual(plain[: plain.index("|---|---|") + 2], with_hits[: plain.index("|---|---|") + 2])

	def test_the_section_is_safe_text_a_tag_or_an_at_name_in_a_hit_cannot_close_a_block_or_notify(self):
		body = gh.render_comment("", "", VERDICT, "", self._checks(hits=[{"rule": "E7", "file": "a.js", "line": 1, "text": "console.log('</details> @someone')"}]))
		self.assertNotIn("</details> @someone", body)

	def test_post_pr_comment_sends_the_section_when_rule_checks_arrive_as_json_text(self):
		sent = []

		def call(method, url, token, payload=None):
			sent.append(payload)
			return [] if method == "GET" else {"id": 1, "html_url": "u"}

		with patch.object(gh, "_token", return_value="t"), patch.object(gh, "_call", side_effect=call):
			gh.post_pr_comment({"pr_url": PR, "verdict": VERDICT, "run_id": "r", "rule_checks": json.dumps(self._checks())}, {})
			self.assertIn("- D1 a/api.py:12", sent[-1]["body"])
			gh.post_pr_comment({"pr_url": PR, "verdict": VERDICT, "run_id": "r", "rule_checks": ""}, {})
			self.assertNotIn("Rule checks", sent[-1]["body"])
			with self.assertRaises(gh.GitHubCommentError):
				gh.post_pr_comment({"pr_url": PR, "verdict": VERDICT, "rule_checks": "not json"}, {})


class TestSeed(FrappeTestCase):
	def test_the_connector_has_check_pr_rules_with_a_handler_that_exists_and_the_comment_takes_its_result(self):
		ops = {o["value"]: o for o in seed.GITHUB_CONNECTOR["operations"]}
		self.assertEqual(ops["check_pr_rules"]["executionType"], "Python Handler")
		self.assertTrue(callable(frappe.get_attr(ops["check_pr_rules"]["handlerPath"])))
		self.assertIn("rule_checks", [f["name"] for f in ops["post_pr_comment"]["fields"]])
