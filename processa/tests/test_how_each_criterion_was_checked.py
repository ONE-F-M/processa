"""WI-005123: sub-point assertion lines in the prompt, and the comment saying how each criterion was checked, UI or API, and when."""

import json
import unittest
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import prepare_pr_comment_passes_how_checked as how_patch
from processa.patches.v1_0 import testing_agent_numbers_sub_points as prompt_patch
from processa.processa_connectors.operations import github as gh
from processa.tests.test_prepare_pr_comment_passes_verdict_fields import PATCHED as STAGING  # the script after the previous patch

PATCHED = how_patch.patched(STAGING)
PROMPT = "intro\n5. write_spec once per criterion.\n6. Tag a test @ui when it is about what a person sees.\n7. run_specs."
UPLOAD = {
	"uploads": [{"criterion": "AC1", "url": "https://v.example/ac1.webm"}],
	"checks": {
		"AC1": {"kind": "ui", "assertions": [{"assertion": "AC1.1: the row is listed", "t_start": 3.4}, {"assertion": "AC1.2: Save is disabled", "t_start": 65.0}]},
		"AC2": {"kind": "api", "assertions": []},
	},
}


def _prepare(script, upload, verdict):
	result = {}
	frappe = MagicMock()
	frappe.get_all.return_value = [MagicMock(result=json.dumps(upload))]
	frappe.parse_json = json.loads
	env = {"instance": MagicMock(), "frappe": frappe, "task_data": {"verdict": verdict, "head_sha": "abcdef123456"}, "result": result}
	exec(script, env)
	return json.loads(result["comment_verdict_json"])


class TestPrompt(unittest.TestCase):
	def test_step_5b_is_added_once_before_step_6(self):
		new = prompt_patch.patched(PROMPT)
		self.assertIn("one assertion line per sub-point", new)
		self.assertIn("h.assertStep(page, 'AC1.2'", new)
		self.assertLess(new.index("5b."), new.index("\n6. Tag"))
		self.assertIsNone(prompt_patch.patched(new))  # idempotent
		self.assertIsNone(prompt_patch.patched("a hand-edited prompt"))  # no anchor: left alone

	def test_the_prefix_stays_the_one_the_stored_scripts_read(self):
		self.assertIn("Keep the 'ACn:' prefix", prompt_patch.STEP)


class TestPreparePrComment(unittest.TestCase):
	def test_it_applies_compiles_and_is_idempotent(self):
		self.assertIsNotNone(PATCHED)
		compile(PATCHED, "prepare_pr_comment", "exec")
		self.assertIsNone(how_patch.patched(PATCHED))
		self.assertIsNone(how_patch.patched("not the staging text"))

	def test_each_row_gets_its_ui_or_api_check_and_the_video_link_stays(self):
		verdict = [{"criterion": "AC1 x", "result": "Pass"}, {"criterion": "AC2 y", "result": "Pass"}, {"criterion": "AC3 z", "result": "Pass"}]
		rows = _prepare(PATCHED, UPLOAD, verdict)
		self.assertEqual(rows[0]["how_checked"]["kind"], "ui")
		self.assertEqual(rows[0]["how_checked"]["assertions"][1]["t_start"], 65.0)
		self.assertEqual(rows[0]["video_url"], "https://v.example/ac1.webm")
		self.assertEqual(rows[1]["how_checked"], {"kind": "api", "assertions": []})
		self.assertNotIn("how_checked", rows[2])  # the answer does not mention AC3

	def test_an_answer_from_an_older_sandbox_without_checks_builds_the_rows_as_before(self):
		old = {"uploads": UPLOAD["uploads"]}
		verdict = [{"criterion": "AC1 x", "result": "Pass", "reason": "ok"}]
		self.assertEqual(_prepare(PATCHED, old, verdict), _prepare(STAGING, old, verdict))

	def test_the_patch_stores_the_script_and_leaves_a_hand_edited_one(self):
		with patch.object(how_patch, "frappe") as frappe:
			frappe.db.get_value.return_value = STAGING
			how_patch.execute()
			frappe.db.set_value.assert_called_once_with("Server Script", how_patch.NAME, "script", PATCHED)
		with patch.object(how_patch, "frappe") as frappe:
			frappe.db.get_value.return_value = STAGING.replace("_links = {}", "_links = dict()")
			how_patch.execute()
			frappe.db.set_value.assert_not_called()


class TestCommentText(unittest.TestCase):
	def _body(self, how):
		return gh.render_comment("", "", [{"criterion": "AC1 | a", "result": "Pass", "evidence": "ok", "how_checked": how}])

	def test_a_ui_check_lists_each_assertion_with_its_time_in_the_video(self):
		body = self._body(UPLOAD["checks"]["AC1"])
		self.assertIn("**How it was checked**", body)
		self.assertIn("Checked in the UI. Time in the video:", body)
		self.assertIn("- 0:03 AC1.1: the row is listed", body)
		self.assertIn("- 1:05 AC1.2: Save is disabled", body)

	def test_an_api_check_says_so_and_a_ui_check_with_no_recorded_time_says_that(self):
		self.assertIn("Checked through the API; no video.", self._body({"kind": "api", "assertions": []}))
		self.assertIn("did not say where in the video", self._body({"kind": "ui", "assertions": []}))

	def test_no_how_checked_or_an_unknown_kind_leaves_the_comment_as_before(self):
		for how in (None, {}, {"kind": "other"}, "text"):
			self.assertNotIn("How it was checked", self._body(how))


if __name__ == "__main__":
	unittest.main()
