"""Prepare PR Comment sends the verdict's checked, failing_assertion and reason_kind on to the comment, and builds the rest as before."""

import json
import unittest
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import prepare_pr_comment_passes_verdict_fields as p

# The script as it stands on staging.
STAGING = '''# Testing Agent - after upload_videos: put each criterion's video link into the verdict, as the JSON the post_pr_comment step sends.
import json
import re


def _id(text):
    _m = re.match(r"^\\s*(AC\\s*\\d+)", str(text or ""), re.I)
    return re.sub(r"\\s+", "", _m.group(1)).upper() if _m else str(text or "").strip()[:40].upper()


_links = {}
if instance:
    _rows = frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name, "action": "upload_videos"}, fields=["result"], order_by="creation desc", limit_page_length=1)
    if _rows and _rows[0].result:
        for _u in (frappe.parse_json(_rows[0].result) or {}).get("uploads") or []:
            if _u.get("url"):
                _links[_id(_u.get("criterion"))] = _u["url"]

_verdict = task_data.get("verdict") or []
result["comment_verdict_json"] = json.dumps([
    {"criterion": v.get("criterion"), "result": v.get("result"), "evidence": v.get("reason") or "", "video_url": _links.get(_id(v.get("criterion")))}
    for v in _verdict
])
result["comment_summary"] = "Run on " + str(task_data.get("head_sha") or "")[:8] + ". The result of each criterion is decided from the spec runs, not from a model's report."
result["videos_linked"] = len(_links)
'''
PATCHED = p.patched(STAGING)


def run(script, verdict):
	result = {}
	env = {"instance": None, "frappe": MagicMock(), "task_data": {"verdict": verdict, "head_sha": "abcdef123456"}, "result": result}
	exec(script, env)
	return json.loads(result["comment_verdict_json"]), result


class TestPassThrough(unittest.TestCase):
	def test_the_patch_applies_and_compiles(self):
		self.assertIsNotNone(PATCHED)
		compile(PATCHED, "prepare_pr_comment", "exec")

	def test_the_three_fields_reach_the_comment_when_the_entry_has_them(self):
		entry = {
			"criterion": "AC1 x",
			"result": "Fail",
			"reason": "boom",
			"checked": ["a (UI)"],
			"failing_assertion": "Expected: 1\nReceived: 2",
			"reason_kind": "agent_failure",
		}
		rows, _ = run(PATCHED, [entry])
		self.assertEqual(rows[0]["checked"], ["a (UI)"])
		self.assertEqual(rows[0]["failing_assertion"], "Expected: 1\nReceived: 2")
		self.assertEqual(rows[0]["reason_kind"], "agent_failure")

	def test_an_entry_without_them_is_built_as_before_and_the_rest_is_unchanged(self):
		verdict = [{"criterion": "AC1 x", "result": "Pass", "reason": "ok"}, {"criterion": "AC2", "result": "Fail", "reason": ""}]
		before, before_result = run(STAGING, verdict)
		after, after_result = run(PATCHED, verdict)
		self.assertEqual(before, after)
		self.assertEqual(before_result, after_result)

	def test_the_video_link_key_is_still_there(self):
		rows, _ = run(PATCHED, [{"criterion": "AC1 x", "result": "Pass", "reason": "ok"}])
		self.assertIn("video_url", rows[0])


class TestPatch(unittest.TestCase):
	def run_patch(self, stored):
		with patch.object(p, "frappe") as frappe:
			frappe.db.get_value.return_value = stored
			p.execute()
		return frappe.db

	def test_it_stores_the_patched_script(self):
		self.run_patch(STAGING).set_value.assert_called_once_with("Server Script", p.NAME, "script", PATCHED)

	def test_running_it_twice_or_on_a_missing_or_hand_edited_script_changes_nothing(self):
		self.run_patch(PATCHED).set_value.assert_not_called()
		self.run_patch(None).set_value.assert_not_called()
		self.run_patch(STAGING.replace('"evidence": v.get("reason") or ""', '"evidence": ""')).set_value.assert_not_called()


if __name__ == "__main__":
	unittest.main()
