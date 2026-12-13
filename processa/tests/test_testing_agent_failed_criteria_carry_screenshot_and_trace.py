"""A failed criterion carries its failing step, screenshot and trace into the PR comment, and the map skips the upload when no spec ran: the
patch applied to copies of the stored scripts and map, what each edited script decides, and how the comment draws a row. Plain unittest."""

import json
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from processa.patches.v1_0 import testing_agent_failed_criteria_carry_screenshot_and_trace as p
from processa.processa_connectors.operations import github as gh
from processa.tests.test_testing_agent_flaky_spec_is_could_not_test import (
	CRITERIA,
	FakeFrappe,
	decide,
	row,
	spec,
)

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "testing_agent")


def fixture(name):
	with open(os.path.join(HERE, name)) as fh:
		return fh.read()


VERDICT_STAGING = fixture("compute_verdict_staging.py.txt")
VERDICT = p.verdict(VERDICT_STAGING)
COMMENT_STAGING = fixture("prepare_pr_comment_staging.py.txt")
COMMENT = p.comment(COMMENT_STAGING)
MAP_STAGING = fixture("map_staging.xml")
MAP = p.bpmn(MAP_STAGING)


def failed(criterion, step=None):
	return {
		**spec(criterion, "failed"),
		"failing_assertion": "boom",
		**({"failing_step": step} if step else {}),
	}


class TestVerdict(unittest.TestCase):
	def test_the_patch_applies_and_compiles(self):
		self.assertIsNotNone(VERDICT)
		compile(VERDICT, "compute_verdict", "exec")

	def test_a_failed_row_carries_the_step_that_failed(self):
		out = decide(VERDICT, [failed("AC1", "expect.toHaveText"), spec("AC2", "passed")])
		self.assertEqual(row(out, "AC1")["failing_step"], "expect.toHaveText")
		self.assertNotIn("failing_step", row(out, "AC2"))
		self.assertEqual(row(out, "AC1")["result"], "Fail")

	def test_the_stored_script_has_no_failing_step(self):
		out = decide(VERDICT_STAGING, [failed("AC1", "expect.toHaveText")])
		self.assertNotIn("failing_step", row(out, "AC1"))

	def test_a_failed_spec_without_a_step_is_a_fail_as_before(self):
		out = decide(VERDICT, [failed("AC1")], criteria=CRITERIA[:1])
		self.assertEqual(row(out, "AC1")["result"], "Fail")
		self.assertNotIn("failing_step", row(out, "AC1"))

	def test_specs_ran_is_true_when_a_spec_passed_failed_or_was_flaky(self):
		for status in ("passed", "failed", "flaky"):
			self.assertTrue(
				decide(VERDICT, [spec("AC1", status)], criteria=CRITERIA[:1])["specs_ran"], status
			)

	def test_specs_ran_is_false_when_nothing_ran(self):
		self.assertFalse(decide(VERDICT, [], criteria=CRITERIA[:1])["specs_ran"])
		self.assertFalse(decide(VERDICT, [spec("AC1", "skipped")], criteria=CRITERIA[:1])["specs_ran"])
		self.assertNotIn("specs_ran", decide(VERDICT_STAGING, [], criteria=CRITERIA[:1]))


def run_comment(script, uploads, verdict, task=None, extra_upload=None):
	result = {}
	answer = {"uploads": uploads, **(extra_upload or {})}
	env = {
		"instance": SimpleNamespace(name="i"),
		"frappe": FakeFrappe({"upload_videos": answer}),
		"task_data": {"verdict": verdict, **(task or {})},
		"result": result,
	}
	exec(script, env)
	return json.loads(result["comment_verdict_json"]), result


FAIL_ROW = {
	"criterion": "AC1 x",
	"result": "Fail",
	"reason": "boom",
	"failing_assertion": "boom",
	"failing_step": "expect.toHaveText",
}


class TestComment(unittest.TestCase):
	def test_the_patch_applies_and_compiles(self):
		self.assertIsNotNone(COMMENT)
		compile(COMMENT, "prepare_pr_comment", "exec")

	def test_the_screenshot_and_trace_links_reach_the_row_and_the_video_link_stays(self):
		uploads = [
			{"criterion": "AC1", "url": "https://x/video", "check": {"kind": "ui"}},
			{"criterion": "AC1", "url": "https://x/shot", "kind": "screenshot"},
			{"criterion": "AC1", "url": "https://x/trace", "kind": "trace"},
		]
		rows, _ = run_comment(COMMENT, uploads, [FAIL_ROW])
		self.assertEqual(rows[0]["video_url"], "https://x/video")
		self.assertEqual(
			(rows[0]["screenshot_url"], rows[0]["trace_url"]), ("https://x/shot", "https://x/trace")
		)
		self.assertEqual(rows[0]["failing_step"], "expect.toHaveText")

	def test_the_stored_script_lets_the_screenshot_overwrite_the_video_link(self):
		uploads = [
			{"criterion": "AC1", "url": "https://x/video"},
			{"criterion": "AC1", "url": "https://x/shot", "kind": "screenshot"},
		]
		rows, _ = run_comment(COMMENT_STAGING, uploads, [FAIL_ROW])
		self.assertEqual(rows[0]["video_url"], "https://x/shot")

	def test_an_upload_that_did_not_go_is_named_on_the_row(self):
		uploads = [{"criterion": "AC1", "url": "https://x/video"}]
		missed = {
			"not_uploaded": [{"criterion": "AC1", "kind": "screenshot", "error": "upload failed (500)"}]
		}
		rows, _ = run_comment(COMMENT, uploads, [FAIL_ROW], extra_upload=missed)
		self.assertEqual(rows[0]["not_uploaded"], ["screenshot"])
		self.assertEqual(rows[0]["video_url"], "https://x/video")
		self.assertEqual(rows[0]["result"], "Fail")

	def test_the_summary_says_when_no_spec_ran(self):
		for task, said in (
			({"testable_count": 2, "specs_ran": False}, True),
			({"testable_count": 2, "specs_ran": True}, False),
			({"testable_count": 0}, False),
			({}, False),
		):
			_, result = run_comment(COMMENT, [], [FAIL_ROW], task)
			self.assertEqual(
				"No spec ran, so no evidence was recorded." in result["comment_summary"], said, task
			)

	def test_a_run_with_no_screenshots_is_built_as_before(self):
		uploads = [{"criterion": "AC1", "url": "https://x/video"}]
		verdict = [{"criterion": "AC1 x", "result": "Pass", "reason": "ok"}]
		self.assertEqual(
			run_comment(COMMENT, uploads, verdict), run_comment(COMMENT_STAGING, uploads, verdict)
		)


def condition(xml, flow):
	found = re.search(
		rf'<sequenceFlow id="{flow}"[^>]*>\s*<conditionExpression>(.*?)</conditionExpression>', xml, re.S
	)
	return found.group(1)


def takes(xml, flow, **names):
	"""Whether the flow's condition holds for these variables; a name it needs but is not given raises NameError."""
	return eval(condition(xml, flow), {}, names)


class TestMap(unittest.TestCase):
	def test_the_upload_runs_only_when_a_spec_ran(self):
		self.assertTrue(takes(MAP, "F_publish", publish=True, testable_count=2, specs_ran=True))
		self.assertFalse(takes(MAP, "F_publish_none", publish=True, testable_count=2, specs_ran=True))

	def test_when_no_spec_ran_the_no_upload_route_is_taken(self):
		self.assertFalse(takes(MAP, "F_publish", publish=True, testable_count=2, specs_ran=False))
		self.assertTrue(takes(MAP, "F_publish_none", publish=True, testable_count=2, specs_ran=False))

	def test_the_routes_that_never_ran_the_verdict_do_not_need_specs_ran(self):
		self.assertTrue(takes(MAP, "F_publish_none", publish=True, testable_count=0))
		self.assertFalse(takes(MAP, "F_publish", publish=True, testable_count=0))
		self.assertFalse(takes(MAP, "F_publish", publish=False, testable_count=2))
		self.assertFalse(takes(MAP, "F_publish_none", publish=False, testable_count=2))

	def test_the_stored_map_uploads_whether_or_not_a_spec_ran(self):
		self.assertTrue(takes(MAP_STAGING, "F_publish", publish=True, testable_count=2))

	def test_a_map_that_has_it_or_lacks_an_anchor_is_left_alone(self):
		self.assertIsNone(p.bpmn(MAP))
		self.assertIsNone(p.bpmn(None))
		without_anchor = MAP_STAGING.replace(
			"publish == True and testable_count != 0<", "publish == True and x<"
		)
		self.assertIsNone(p.bpmn(without_anchor))


class TestRender(unittest.TestCase):
	def render(self, **extra):
		return gh.render_comment("", "", [{**FAIL_ROW, "evidence": "boom", **extra}])

	def test_a_failed_row_shows_the_step_the_screenshot_and_the_trace(self):
		body = self.render(
			screenshot_url="https://x/shot", trace_url="https://x/trace", video_url="https://x/video"
		)
		self.assertIn("**Failing step**\n\nexpect.toHaveText", body)
		self.assertIn("**Screenshot**\n\nhttps://x/shot", body)
		self.assertIn("**Trace**\n\nhttps://x/trace", body)
		self.assertIn("**Video**\n\nhttps://x/video", body)

	def test_a_screenshot_that_did_not_upload_says_so_and_the_video_and_result_stay(self):
		body = self.render(video_url="https://x/video", not_uploaded=["screenshot"])
		self.assertIn("screenshot not uploaded", body)
		self.assertIn("https://x/video", body)
		self.assertIn("| AC1 | Fail |", body)

	def test_an_unknown_kind_is_not_drawn(self):
		self.assertNotIn("not uploaded", self.render(not_uploaded=["<script>"]))

	def test_a_row_without_them_is_drawn_as_before(self):
		body = self.render(failing_step=None)
		for text in ("Failing step", "Screenshot", "Trace", "not uploaded"):
			self.assertNotIn(text, body)

	def test_the_step_is_shown_only_for_a_fail(self):
		body = gh.render_comment(
			"", "", [{"criterion": "AC1 x", "result": "Pass", "evidence": "ok", "failing_step": "s"}]
		)
		self.assertNotIn("Failing step", body)


class TestPatch(unittest.TestCase):
	def run_patch(self, stored):
		with (
			patch.object(p, "frappe") as frappe,
			patch("processa.api.deploy.compile_process_model") as compile_map,
		):
			frappe.db.get_value.side_effect = lambda doctype, name, field: stored[(doctype, name)]
			p.execute()
		return frappe.db, compile_map

	def stored(self, **overrides):
		return {
			("Server Script", p.VERDICT): overrides.get("verdict", VERDICT_STAGING),
			("Server Script", p.COMMENT): overrides.get("comment", COMMENT_STAGING),
			("BPMN Process Model", p.MAP): overrides.get("map", MAP_STAGING),
		}

	def test_it_stores_the_three_and_recompiles_the_map_once(self):
		db, compile_map = self.run_patch(self.stored())
		fields = {call.args[:3]: call.args[3] for call in db.set_value.call_args_list}
		self.assertEqual(fields[("Server Script", p.VERDICT, "script")], VERDICT)
		self.assertEqual(fields[("Server Script", p.COMMENT, "script")], COMMENT)
		self.assertEqual(fields[("BPMN Process Model", p.MAP, "bpmn_xml")], MAP)
		compile_map.assert_called_once_with(p.MAP)

	def test_running_it_again_or_on_hand_edited_text_changes_nothing_and_does_not_recompile(self):
		db, compile_map = self.run_patch(self.stored(verdict=VERDICT, comment=COMMENT, map=MAP))
		db.set_value.assert_not_called()
		compile_map.assert_not_called()
		edited = self.stored(verdict="# edited", comment="# edited", map="<definitions/>")
		db, compile_map = self.run_patch(edited)
		db.set_value.assert_not_called()
		compile_map.assert_not_called()


if __name__ == "__main__":
	unittest.main()

# Run by the Testing Agent acceptance suite.
