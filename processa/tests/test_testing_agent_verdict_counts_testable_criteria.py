"""The Work Item comment, test_verdict and the A2A summary count only the testable criteria; nothing else changes."""

import unittest
from types import SimpleNamespace

from processa.patches.v1_0 import testing_agent_verdict_counts_testable_criteria as p

# The two stored scripts as they were before the patch.
COMMENT = """# Testing Agent - after post_pr_comment: comment on the Work Item and record the verdict and the run on it. Runs only when publishing is on.
_verdict = task_data.get("verdict") or []
_passed = len([v for v in _verdict if v.get("result") == "Pass"])
_url = (task_data.get("pr_comment") or {}).get("comment_url") or ""
result["pr_comment_url"] = _url
_overall = "Could not test"
if [v for v in _verdict if v.get("result") == "Fail"]:
    _overall = "Fail"
elif _verdict and _passed == len(_verdict):
    _overall = "Pass"

_wi = (task_data.get("work_item") or "").strip()
if _wi and frappe.db.exists("Work Item", _wi):
    _text = "<b>Testing Agent</b><br>Acceptance test: " + str(_passed) + " of " + str(len(_verdict)) + " criteria passed."
    if _url:
        _text += '<br><a href="' + _url + '">The comment on the pull request</a>'
    else:
        _text += "<br>The pull request comment could not be posted."
    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)
    frappe.db.set_value("Work Item", _wi, {"test_verdict": _overall, "test_run": context_docname})
    result["work_item_commented"] = True
"""
A2A = """# Testing Agent - report the outcome to the A2A Task and complete it.
_text = (testing_agent_report or "").strip() or "The Testing Agent finished but produced no report."
_answer = {
    "text": _text,
    "summary": "Acceptance test: " + str(task_data.get("criteria_passed") or 0) + " of " + str(task_data.get("criteria_total") or 0) + " criteria passed",
    "routing_reason": task_data.get("routing_reason"),
    "verdict": task_data.get("verdict"),
    "failing_criteria": [v.get("criterion") for v in (task_data.get("verdict") or []) if v.get("result") == "Fail"],
    "pr_comment_url": task_data.get("pr_comment_url"),
    "publishing": "on" if task_data.get("publish") is not False else "off",
    "pr_head_sha": task_data.get("head_sha"),
}
frappe.db.set_value("A2A Task", context_docname, {
    "result": frappe.as_json(_answer),
    "status_message": _answer["summary"],
    "state": "completed",
})
result["answered"] = True
from processa.a2a import delegation
delegation.sync_from_task(frappe.get_doc("A2A Task", context_docname))
"""

AFTER_COMMENT = p.patched(COMMENT, p.EDITS[p.COMMENT])
AFTER_A2A = p.patched(A2A, p.EDITS[p.A2A])


def row(result, label=None):
	return {"criterion": "AC", "result": result, **({"triage_label": label} if label else {})}


def run_comment(script, verdict):
	"""Run the comment script with a fake frappe; returns (overall verdict, comment text)."""
	seen = {}
	doc = SimpleNamespace(add_comment=lambda kind, text: seen.update(text=text))
	frappe = SimpleNamespace(
		db=SimpleNamespace(exists=lambda *a: True, set_value=lambda dt, name, values: seen.update(values)),
		get_doc=lambda *a: doc,
	)
	scope = {"frappe": frappe, "task_data": {"verdict": verdict, "work_item": "item-1"}, "result": {}, "context_docname": "A2A-1"}
	exec(script, scope)
	return seen["test_verdict"], seen["text"]


def run_a2a(script, verdict):
	"""Run the A2A script with a fake frappe; returns the summary."""
	seen = {}
	frappe = SimpleNamespace(
		db=SimpleNamespace(set_value=lambda dt, name, values: seen.update(values)),
		as_json=lambda d: d,
		get_doc=lambda *a: None,
	)
	passed = len([v for v in verdict if v["result"] == "Pass"])
	task_data = {"verdict": verdict, "criteria_passed": passed, "criteria_total": len(verdict)}
	scope = {"frappe": frappe, "task_data": task_data, "testing_agent_report": "r", "result": {}, "context_docname": "A2A-1"}
	import sys, types

	delegation = types.ModuleType("processa.a2a.delegation")
	delegation.sync_from_task = lambda doc: None
	sys.modules["processa.a2a.delegation"] = delegation
	import processa.a2a as a2a_pkg

	a2a_pkg.delegation = delegation
	exec(script, scope)
	return seen["result"]["summary"]


class TestTestableWording(unittest.TestCase):
	def test_both_patches_apply_compile_and_do_nothing_twice(self):
		for after in (AFTER_COMMENT, AFTER_A2A):
			self.assertIsNotNone(after)
			compile(after, "script", "exec")
		self.assertIsNone(p.patched(AFTER_COMMENT, p.EDITS[p.COMMENT]))
		self.assertIsNone(p.patched(AFTER_A2A, p.EDITS[p.A2A]))
		self.assertIsNone(p.patched("something else", p.EDITS[p.COMMENT]))

	def test_before_the_patch_a_not_testable_criterion_made_the_verdict_could_not_test(self):
		verdict, text = run_comment(COMMENT, [row("Pass", "ui"), row("Could not test", "unit_test")])
		self.assertEqual(verdict, "Could not test")
		self.assertIn("1 of 2 criteria passed", text)

	def test_when_every_testable_criterion_passes_the_verdict_is_pass_and_the_text_says_so(self):
		verdict, text = run_comment(AFTER_COMMENT, [row("Pass", "ui"), row("Pass", "api"), row("Could not test", "unit_test")])
		self.assertEqual(verdict, "Pass")
		self.assertIn("2 of 2 testable criteria passed, 1 not testable here", text)

	def test_a_fail_is_still_a_fail(self):
		verdict, _ = run_comment(AFTER_COMMENT, [row("Pass", "ui"), row("Fail", "api"), row("Could not test", "unit_test")])
		self.assertEqual(verdict, "Fail")

	def test_a_testable_criterion_that_could_not_be_tested_is_not_a_pass(self):
		verdict, _ = run_comment(AFTER_COMMENT, [row("Pass", "ui"), row("Could not test", "ui")])
		self.assertEqual(verdict, "Could not test")

	def test_nothing_testable_is_could_not_test(self):
		verdict, _ = run_comment(AFTER_COMMENT, [row("Could not test", "unit_test")])
		self.assertEqual(verdict, "Could not test")

	def test_an_untriaged_run_keeps_the_old_text_and_verdict(self):
		verdict, text = run_comment(AFTER_COMMENT, [row("Pass"), row("Pass")])
		self.assertEqual(verdict, "Pass")
		self.assertIn("2 of 2 criteria passed.", text)

	def test_the_a2a_summary_counts_the_testable_ones(self):
		v = [row("Pass", "ui"), row("Could not test", "unit_test"), row("Could not test", "native_device")]
		self.assertEqual(run_a2a(A2A, v), "Acceptance test: 1 of 3 criteria passed")
		self.assertEqual(run_a2a(AFTER_A2A, v), "Acceptance test: 1 of 1 testable criteria passed, 2 not testable here")
		self.assertEqual(run_a2a(AFTER_A2A, [row("Pass"), row("Fail")]), "Acceptance test: 1 of 2 criteria passed")
