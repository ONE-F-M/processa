# Copyright (c) 2026, one-fm and contributors
"""Compute Verdict's pass evidence names what the spec asserted and says when a check had nothing to film. The verdict itself is untouched."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.patches.v1_0 import verdict_evidence_names_the_assertion as p

# Testing Agent: Compute Verdict as it stands on production (25 Nov 2026), so the patch is tried against the real text.
PRODUCTION = r"""# Testing Agent - the verdict, decided from the spec runs and never from what a model says. Pass needs a passing spec on the PR head
# and, where the criterion has a changed-behavior spec, a failure of it on the base. A Fail never escalates; a Sonnet run that
# struggled (error, tool error, or half or more criteria it could not test for its own reasons) escalates to Opus once.
import re

_criteria = task_data.get("criteria") or []
_head = []
_base = []
_tool_errors = 0
if instance:
    for _row in frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name}, fields=["action", "state", "result", "creation"], order_by="creation desc", limit_page_length=60):
        if _row.state == "failed":
            _tool_errors += 1
    for _action in ("run_specs", "run_specs_on_base"):
        _rows = frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name, "action": _action}, fields=["result"], order_by="creation desc", limit_page_length=1)
        if _rows and _rows[0].result:
            _entries = (frappe.parse_json(_rows[0].result) or {}).get("results") or []
            if _action == "run_specs":
                _head = _entries
            else:
                _base = _entries

verdict = []
_own = 0
for _c in _criteria or ["(none given)"]:
    _m = re.match(r"^(AC\s*\d+)", _c.strip(), re.I)
    _id = re.sub(r"\s+", "", _m.group(1)).upper() if _m else ""
    _h = [e for e in _head if re.sub(r"\s+", "", str(e.get("criterion") or "")).upper() == _id] if _id else []
    _b = [e for e in _base if re.sub(r"\s+", "", str(e.get("criterion") or "")).upper() == _id] if _id else []
    _states = [e.get("status") for e in _h]
    if not _h:
        _res, _why, _is_own = "Could not test", "No spec ran for this criterion.", True
    elif "could_not_test" in _states:
        _res = "Could not test"
        _why = next((e.get("reason") for e in _h if e.get("status") == "could_not_test" and e.get("reason")), "It cannot be tested here.")
        _is_own = False
    elif "failed" in _states:
        _res = "Fail"
        _why = next((e.get("failing_assertion") for e in _h if e.get("status") == "failed" and e.get("failing_assertion")), "A spec failed on the PR head.")
        _is_own = False
    elif not [s for s in _states if s in ("passed", "flaky")]:
        _res, _why, _is_own = "Could not test", "All of its specs were skipped.", True
    elif _b and [e for e in _b if e.get("status") in ("passed", "flaky")]:
        _res, _why, _is_own = "Could not test", "Its changed-behavior spec also passes on the base code, so it does not prove the change.", True
    else:
        _res, _is_own = "Pass", False
        _why = "Passes on the PR head" + (" and fails on the base." if _b else ".") + (" One spec was flaky." if "flaky" in _states else "")
    if _is_own:
        _own += 1
    verdict.append({"criterion": _c, "result": _res, "reason": _why})

result["verdict"] = verdict
result["criteria_passed"] = len([v for v in verdict if v["result"] == "Pass"])
result["criteria_total"] = len(verdict)
result["could_not_test_own"] = _own

_why_escalate = ""
_err = task_data.get("test_sonnet_error_code")
if task_data.get("review_tier") == "sonnet" and not task_data.get("escalated"):
    if _err:
        _why_escalate = "the Sonnet run ended with " + str(_err)
    elif _tool_errors:
        _why_escalate = str(_tool_errors) + " sandbox call(s) failed"
    elif _criteria and _own * 2 >= len(_criteria):
        _why_escalate = str(_own) + " of " + str(len(_criteria)) + " criteria could not be tested for the run's own reasons"
result["escalate"] = bool(_why_escalate)
if _why_escalate:
    result["review_tier"] = "opus"
    result["escalated"] = True
    result["needs_tools"] = False
    result["routing_reason"] = (task_data.get("routing_reason") or "") + "; escalated to Opus once: " + _why_escalate
"""


def spec(file, *asserts):
	body = "\n".join(f"  // ASSERT {line}" for line in asserts)
	return {"file": file, "content": f"test('x', async () => {{\n{body}\n}});\n"}


def run(script, criteria, head, base=(), specs=()):
	"""Runs the script the way a Server Script would. Returns its result dict."""

	def get_all(doctype, filters=None, fields=None, order_by=None, limit_page_length=None, **_):
		action = (filters or {}).get("action")
		if action == "write_spec":
			return [
				SimpleNamespace(request_payload=json.dumps({"action": "write_spec", "args": s}))
				for s in specs
			]
		if action in ("run_specs", "run_specs_on_base"):
			entries = head if action == "run_specs" else base
			return [SimpleNamespace(result=json.dumps({"results": list(entries)}))]
		return []

	frappe = MagicMock()
	frappe.get_all.side_effect = get_all
	frappe.parse_json = lambda text: json.loads(text) if isinstance(text, str) else text
	namespace = {
		"frappe": frappe,
		"task_data": {"criteria": list(criteria)},
		"instance": SimpleNamespace(name="inst-1"),
		"result": {},
	}
	exec(compile(script, "compute_verdict", "exec"), namespace)
	return namespace["result"]


def passed(criterion):
	return {"criterion": criterion, "status": "passed"}


PATCHED = PRODUCTION.replace(p.ANCHOR_FIND, p.FIND + p.ANCHOR_FIND).replace(
	p.ANCHOR_PASS, p.ANCHOR_PASS + p.PASS
)
CRITERIA = ["AC1 | Given a | Then b", "AC2 | Given c | Then d"]


class TestEvidence(unittest.TestCase):
	def test_an_api_only_check_says_so_and_names_the_assertion(self):
		out = run(
			PATCHED,
			CRITERIA[:1],
			[passed("AC1")],
			[{"criterion": "AC1", "status": "failed"}],
			[
				spec(
					"ac1.spec.js",
					'AC1: calling /api/method/x.y answers "Failed to get method" (server, REST)',
				)
			],
		)
		why = out["verdict"][0]["reason"]
		self.assertTrue(why.startswith("Passes on the PR head and fails on the base."))
		self.assertIn("Checked through the API; no video.", why)
		self.assertIn('Checked: calling /api/method/x.y answers "Failed to get method" (server, REST)', why)

	def test_a_criterion_with_a_ui_assertion_keeps_its_video_and_only_names_the_assertion(self):
		out = run(
			PATCHED,
			CRITERIA[:1],
			[passed("AC1")],
			(),
			[spec("a.spec.js", "AC1: the page lists every user in its own row (UI)")],
		)
		why = out["verdict"][0]["reason"]
		self.assertNotIn("no video", why)
		self.assertIn("Checked: the page lists every user in its own row (UI)", why)

	def test_one_ui_assertion_among_api_ones_counts_as_a_ui_criterion_and_the_rest_are_counted(self):
		specs = [
			spec("a.spec.js", "AC1: first (server, REST)", "AC1: second (UI)"),
			spec("b.spec.js", "ac 1: third (server)"),
		]
		why = run(PATCHED, CRITERIA[:1], [passed("AC1")], (), specs)["verdict"][0]["reason"]
		self.assertNotIn("no video", why)
		self.assertIn("Checked: first (server, REST) (and 2 more)", why)

	def test_a_criterion_with_no_recorded_assertion_keeps_the_old_evidence_exactly(self):
		for specs in ((), [spec("a.spec.js", "AC2: other (UI)")]):
			before = run(PRODUCTION, CRITERIA[:1], [passed("AC1")], (), specs)["verdict"]
			self.assertEqual(run(PATCHED, CRITERIA[:1], [passed("AC1")], (), specs)["verdict"], before)

	def test_a_long_assertion_is_cut_so_the_comment_cell_stays_short(self):
		why = run(
			PATCHED,
			CRITERIA[:1],
			[passed("AC1")],
			[{"criterion": "AC1", "status": "failed"}],
			[spec("a.spec.js", "AC1: " + "x" * 400 + " (server, REST)")],
		)["verdict"][0]["reason"]
		self.assertLessEqual(len(why), 290)
		self.assertIn("no video", why)

	def test_the_verdict_counts_and_escalation_are_the_same_as_before_for_every_outcome(self):
		head = [
			passed("AC1"),
			{"criterion": "AC2", "status": "failed", "failing_assertion": "expected 1 got 2"},
		]
		for base in (
			(),
			[{"criterion": "AC1", "status": "failed"}],
			[{"criterion": "AC1", "status": "passed"}],
		):
			specs = [spec("a.spec.js", "AC1: one (server, REST)", "AC2: two (UI)")]
			before, after = (
				run(PRODUCTION, CRITERIA, head, base, specs),
				run(PATCHED, CRITERIA, head, base, specs),
			)
			for key in ("criteria_passed", "criteria_total", "could_not_test_own", "escalate"):
				self.assertEqual(after[key], before[key], (key, base))
			self.assertEqual(
				[v["result"] for v in after["verdict"]], [v["result"] for v in before["verdict"]]
			)
			self.assertEqual(
				after["verdict"][1], before["verdict"][1]
			)  # a fail and a not-tested keep their own reason

	def test_a_criterion_that_could_not_be_tested_keeps_its_reason(self):
		out = run(PATCHED, CRITERIA, [], (), [spec("a.spec.js", "AC1: one (server, REST)")])
		self.assertEqual([v["reason"] for v in out["verdict"]], ["No spec ran for this criterion."] * 2)


class TestPatch(unittest.TestCase):
	def _run(self, script):
		store = {} if script is None else {p.NAME: script}
		with patch.object(p.frappe, "db", new=MagicMock()) as db:
			db.get_value.side_effect = lambda dt, n, f: store.get(n)
			db.set_value.side_effect = lambda dt, n, f, v: store.update({n: v})
			p.execute()
		return store

	def test_the_production_script_gets_both_blocks_once_and_still_compiles(self):
		once = self._run(PRODUCTION)[p.NAME]
		self.assertEqual(once, PATCHED)
		compile(once, "compute_verdict", "exec")
		self.assertEqual(self._run(once)[p.NAME], once)

	def test_a_missing_script_or_one_without_both_anchors_is_left_alone(self):
		self.assertEqual(self._run(None), {})
		for script in (
			"pass\n",
			PRODUCTION.replace(p.ANCHOR_FIND, "x = 1\n"),
			PRODUCTION.replace(p.ANCHOR_PASS, "        _why = 'x'\n"),
		):
			self.assertEqual(self._run(script), {p.NAME: script})
