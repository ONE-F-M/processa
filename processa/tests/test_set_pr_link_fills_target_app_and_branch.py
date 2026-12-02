# Copyright (c) 2026, one-fm and contributors
"""Set PR Link fills an empty Target App and Branch from the pull request, never overwrites them, and the patch adds that once."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import set_pr_link_fills_target_app_and_branch as p

ORIGINAL = 'if pr_url:\n' + p.ANCHOR
OPTIONS = "\nstaging\ntest-production\nversion-15\nversion-16\nprocessa-refactor"


def run_script(pr_url, work_item, repos, task_data=None):
	"""Runs the patched script the way a Server Script would. Returns what it wrote to the Work Item."""
	written = {}
	frappe = MagicMock()
	frappe.db.get_value.return_value = dict(work_item)
	frappe.db.set_value.side_effect = lambda dt, name, field, value: written.update({field: value})
	frappe.get_all.return_value = repos
	frappe.get_meta.return_value.get_field.return_value = SimpleNamespace(options=OPTIONS)
	script = ORIGINAL + p.FILL
	exec(compile(script, "set_pr_link", "exec"), {"frappe": frappe, "pr_url": pr_url, "context_docname": "WORKITEM-1", "task_data": task_data or {}})
	return written


PR = "https://github.com/ONE-F-M/processa/pull/1694"


class TestScript(unittest.TestCase):
	def test_an_empty_work_item_gets_the_repository_and_the_base_branch(self):
		written = run_script(PR, {"target_app": None, "git_branch": ""}, ["one_bpmn", "processa"], {"base_branch": "version-15"})
		self.assertEqual(written, {"pr_link": PR, "target_app": "processa", "git_branch": "version-15"})

	def test_the_record_named_like_the_repository_wins_and_a_single_record_is_used(self):
		self.assertEqual(run_script(PR, {}, ["one_bpmn", "processa"])["target_app"], "processa")
		self.assertEqual(run_script("https://github.com/ONE-F-M/one_fm/pull/7497", {}, ["one_fm"])["target_app"], "one_fm")

	def test_values_already_on_the_work_item_are_kept(self):
		written = run_script(PR, {"target_app": "frappe_agile", "git_branch": "staging"}, ["processa"], {"base_branch": "version-15"})
		self.assertEqual(written, {"pr_link": PR})

	def test_an_unknown_repository_or_a_branch_the_field_does_not_allow_is_left_empty(self):
		self.assertEqual(run_script("https://github.com/ONE-F-M/secret/pull/1", {}, [], {"base_branch": "feature/x"}), {"pr_link": "https://github.com/ONE-F-M/secret/pull/1"})

	def test_no_base_branch_from_the_webhook_still_sets_the_app(self):
		self.assertEqual(run_script(PR, {}, ["processa"]), {"pr_link": PR, "target_app": "processa"})


class TestPatch(unittest.TestCase):
	def _run(self, script):
		store = {} if script is None else {p.NAME: script}
		with patch.object(p.frappe, "db", new=MagicMock()) as db:
			db.get_value.side_effect = lambda dt, n, f: store.get(n)
			db.set_value.side_effect = lambda dt, n, f, v: store.update({n: v})
			p.execute()
		return store

	def test_the_block_goes_right_after_the_pr_link_line_once(self):
		once = self._run(ORIGINAL)[p.NAME]
		self.assertEqual(once, ORIGINAL + p.FILL)
		compile(once, "set_pr_link", "exec")
		self.assertEqual(self._run(once)[p.NAME], once)

	def test_a_missing_script_or_one_without_the_anchor_is_left_alone(self):
		self.assertEqual(self._run(None), {})
		self.assertEqual(self._run("pass\n"), {p.NAME: "pass\n"})
