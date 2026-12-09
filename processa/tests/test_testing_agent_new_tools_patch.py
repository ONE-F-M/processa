"""The patch that gives the Testing Agent's newer tools their base_branch fallback and recompiles its map."""

import unittest
from unittest.mock import MagicMock, patch

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME
from processa.patches.v1_0 import testing_agent_new_tools_are_offered_and_run as new_tools_patch

BARE = 'a = 1\ngit_branch = (task_data.get("git_branch") or "").strip()\nb = 2'
FALLS_BACK = 'git_branch = (task_data.get("git_branch") or task_data.get("base_branch") or "").strip()'


class TestFallback(unittest.TestCase):
	def test_a_bare_git_branch_line_falls_back_to_base_branch_and_nothing_else_changes(self):
		out = new_tools_patch.with_fallback(BARE)
		self.assertEqual(out, "a = 1\n" + FALLS_BACK + "\nb = 2")

	def test_a_script_that_already_falls_back_is_left_as_it_is(self):
		self.assertEqual(new_tools_patch.with_fallback(FALLS_BACK), FALLS_BACK)


class TestExecute(unittest.TestCase):
	def run_patch(self, scripts, map_exists, compile_mock):
		fake = MagicMock()
		fake.get_all.return_value = list(scripts)
		fake.db.get_value.side_effect = lambda doctype, name, field: scripts[name]
		fake.db.exists.return_value = map_exists
		with patch.object(new_tools_patch, "frappe", fake), patch("processa.api.deploy.compile_process_model", compile_mock):
			new_tools_patch.execute()
		return fake

	def test_each_script_with_a_bare_line_is_rewritten_and_the_map_is_compiled(self):
		compile_mock = MagicMock()
		fake = self.run_patch({"Sandbox Tool: Model Mode": BARE, "Sandbox Tool: Get Value": BARE}, True, compile_mock)
		self.assertEqual(
			[c.args for c in fake.db.set_value.call_args_list],
			[("Server Script", n, "script", "a = 1\n" + FALLS_BACK + "\nb = 2") for n in ("Sandbox Tool: Model Mode", "Sandbox Tool: Get Value")],
		)
		fake.db.exists.assert_called_once_with("BPMN Process Model", MAP_NAME)
		compile_mock.assert_called_once_with(MAP_NAME)

	def test_a_site_without_the_map_still_gets_the_scripts_fixed_but_no_compile(self):
		compile_mock = MagicMock()
		fake = self.run_patch({"Sandbox Tool: Model Mode": BARE}, False, compile_mock)
		fake.db.set_value.assert_called_once()
		compile_mock.assert_not_called()

	def test_a_failed_compile_is_logged_and_does_not_stop_the_migrate(self):
		fake = self.run_patch({}, True, MagicMock(side_effect=ValueError("boom")))
		fake.log_error.assert_called_once()
		self.assertIn("recompile failed", fake.log_error.call_args.kwargs["title"])
