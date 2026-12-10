"""The Testing Agent's report says whether the coding agent's unit tests passed on the commit under test, and a unit-test criterion is
decided from that run when it ran on the same commit.

A coding agent's run_tests call is an Agent Sandbox Run row (action run_tests, commit_sha, result with status, failing_tests and the
stdout_tail whose first line names the test modules). Four stored Server Scripts and the two Testing Agent prompts change:

- "Measure the PR" looks that row up by work item and the PR head sha, and writes coding_agent_unit (state, modules, reuse) and the
  line "Unit tests: ..." for each of its five values. A row is reused only when both runs pick tests the same way: the coding agent's
  run_tests also runs node tests, and picks its changed files from the working branch, while run_pr_tests picks the modules for the PR's
  files. So the row must list only Python test modules, each one a module run_pr_tests would pick for a file of the PR, and it must
  include every test module the PR itself adds or changes; otherwise run_pr_tests runs as before. Where a unit_test criterion exists
  and the row is reusable, the instruction says not to call run_pr_tests.
- "Compute Verdict" decides a unit_test criterion from that row when no run_pr_tests ran, with the same rules (a failing test is a Fail,
  passing tests are a Pass only when the PR adds or changes a test file, no matching test is Could not test) and says so in the
  criterion's reason. It sets unit_tests_line: the coding agent's line, or "run by the Testing Agent" when run_pr_tests ran. The line
  never changes a verdict.
- "Prepare PR Comment" adds the line to the comment summary, and "Comment on the Work Item" to its text.
- Both Testing Agent prompts say the instruction can name the coding agent's run as the check, and then run_pr_tests is not called.

A stored text is left alone when it already has the change or lacks the text the change goes on (edited by hand)."""

import frappe

from processa.patches.v1_0.testing_agent_runs_the_prs_unit_tests import AGENTS, STEP, UNIT_RESULT
from processa.patches.v1_0.testing_agent_verdict_counts_testable_criteria import COMMENT, COMMENT_TEXT_NEW

MEASURE = "Testing Agent: Measure the PR"
VERDICT = "Testing Agent: Compute Verdict"
PREPARE = "Testing Agent: Prepare PR Comment"
MARK = "coding_agent_unit"

# Appended to Measure the PR, which has paths (the PR's files), result["head_sha"] and task_data by then.
MEASURE_BLOCK = '''
# The coding agent's own unit-test run on this commit: an Agent Sandbox Run row, action run_tests, commit_sha the PR head.
_TEST_FILE = re.compile(r"(^|/)(test_[^/]+\\.py|[^/]+\\.test\\.(m?js|ts))$")
result["tests_changed"] = [p for p in paths if _TEST_FILE.search(p or "")][:50]


def _test_modules(path):
    """The dotted test modules run_pr_tests would pick for one changed file: the test file itself, or the one beside or above it."""
    if not (path.endswith(".py") or path.endswith(".json")):
        return []
    _folder, _slash, _stem = path.rsplit(".", 1)[0].rpartition("/")
    if path.endswith(".py") and _stem.startswith("test_"):
        return [path[:-3].replace("/", ".")]
    _parent = _folder.rpartition("/")[0]
    return [(_f + "/test_" + _stem).replace("/", ".") for _f in (_folder, _folder + "/tests", _parent + "/tests")]


_ca = {"state": "unknown", "reuse": False, "first_failing": "", "modules": [], "line": "Unit tests: unknown, the run records could not be read"}
try:
    _rows = []
    if task_data.get("work_item") and result.get("head_sha"):
        _rows = frappe.get_all("Agent Sandbox Run", filters={"work_item": task_data["work_item"], "action": "run_tests", "commit_sha": result["head_sha"]}, fields=["name", "result"], order_by="creation desc", limit_page_length=1)
    if not _rows:
        _ca["state"] = "not_run"
        _ca["line"] = "Unit tests: not run by the coding agent for this commit"
    else:
        _res = frappe.parse_json(_rows[0].result or "{}")
        if not isinstance(_res, dict) or _res.get("status") not in ("tests_passed", "tests_failed"):
            raise ValueError("the run's result cannot be read")
        _out = str(_res.get("stdout_tail") or "")
        _head = re.match(r"\\s*Test modules run: ([^\\n]*)", _out)
        _ca["modules"] = [m.strip() for m in _head.group(1).split(",") if m.strip()] if _head else []
        if _res["status"] == "tests_failed":
            _names = [str(n) for n in (_res.get("failing_tests") or [])]
            _ca["state"] = "failed"
            _ca["first_failing"] = _names[0] if _names else ""
            _ca["line"] = "Unit tests: failed, run by the coding agent on this commit" + (": " + _names[0] if _names else "")
        elif "no tests ran" in _out.lower():
            _ca["state"] = "none_matched"
            _ca["line"] = "Unit tests: none matched the changed files"
        else:
            _ca["state"] = "passed"
            _ca["line"] = "Unit tests: passed, run by the coding agent on this commit"
        _picked = set(m for p in paths for m in _test_modules(p or ""))
        _mine = set(_test_modules(p)[0] for p in result["tests_changed"] if p.endswith(".py"))
        _ca["reuse"] = bool(
            _ca["state"] in ("passed", "failed") and _ca["modules"]
            and all("/" not in m and not m.endswith((".js", ".mjs", ".ts")) for m in _ca["modules"])
            and set(_ca["modules"]) <= _picked and _mine <= set(_ca["modules"])
        )
except Exception:
    _ca = {"state": "unknown", "reuse": False, "first_failing": "", "modules": [], "line": "Unit tests: unknown, the run records could not be read"}
result["coding_agent_unit"] = _ca
if _ca["reuse"] and result.get("instruction"):
    result["instruction"] = result["instruction"].replace("after prepare_site and checkout_pr_head, call run_pr_tests once.", "the coding agent's own unit-test run on this commit decides them, so do not call run_pr_tests.")
'''

# In Compute Verdict, straight after the last run_pr_tests row is read (UNIT_RESULT): without one, take the coding agent's run.
VERDICT_ANCHOR = "        _unit = frappe.parse_json(_unit_rows[0].result) or {}\n"
VERDICT_FALLBACK = VERDICT_ANCHOR + '''_unit_ran = bool(_unit)
_unit_from_coding_agent = False
_ca = task_data.get("coding_agent_unit") or {}
if not _unit and _ca.get("reuse") and _ca.get("state") in ("passed", "failed"):
    _unit = {"outcome": _ca["state"], "failing": [_ca["first_failing"]] if _ca.get("first_failing") else [], "modules": _ca.get("modules") or [], "tests_changed": task_data.get("tests_changed") or []}
    _unit_from_coding_agent = True
'''

# Appended to Compute Verdict. It only words the criteria it already decided and sets the line; it never changes a result.
VERDICT_BLOCK = '''
# The unit-test line of the report. It is wording only: just the criteria labelled unit_test count towards the verdict.
for _v in verdict:
    if _unit_from_coding_agent and _v.get("triage_label") == "unit_test":
        _v["reason"] = str(_v.get("reason") or "") + " (decided from the coding agent's unit-test run on this commit)"
        _v["decided_from"] = "coding_agent_run"
if _unit_ran:
    if _unit.get("outcome") == "no_tests":
        result["unit_tests_line"] = "Unit tests: none matched the changed files"
    else:
        result["unit_tests_line"] = "Unit tests: " + ("failed" if _unit.get("outcome") == "failed" else "passed") + ", run by the Testing Agent on this commit"
else:
    result["unit_tests_line"] = _ca.get("line") or "Unit tests: unknown, the run records could not be read"
'''

PREPARE_BLOCK = '''
# The unit-test line, after the summary.
if task_data.get("unit_tests_line"):
    result["comment_summary"] = (result.get("comment_summary") or "") + " " + str(task_data["unit_tests_line"]) + "."
'''

COMMENT_LINE = COMMENT_TEXT_NEW + '''    if task_data.get("unit_tests_line"):
        _text += "<br>" + str(task_data["unit_tests_line"]) + "."
'''

PROMPT_EXTRA = " If the instruction says the coding agent's own unit-test run decides a criterion, do not call run_pr_tests for it."


def measure(script):
	return None if not script or MARK in script else script.rstrip("\n") + "\n" + MEASURE_BLOCK


def verdict(script):
	if not script or "_unit_from_coding_agent" in script or script.count(VERDICT_ANCHOR) != 1 or UNIT_RESULT not in script:
		return None
	return script.replace(VERDICT_ANCHOR, VERDICT_FALLBACK).rstrip("\n") + "\n" + VERDICT_BLOCK


def prepare(script):
	return None if not script or "unit_tests_line" in script else script.rstrip("\n") + "\n" + PREPARE_BLOCK


def comment(script):
	if not script or "unit_tests_line" in script or script.count(COMMENT_TEXT_NEW) != 1:
		return None
	return script.replace(COMMENT_TEXT_NEW, COMMENT_LINE)


def prompt(text):
	if not text or PROMPT_EXTRA in text or text.count(STEP) != 1:
		return None
	return text.replace(STEP, STEP + PROMPT_EXTRA)


def execute():
	for doctype, name, field, change in (
		("Server Script", MEASURE, "script", measure),
		("Server Script", VERDICT, "script", verdict),
		("Server Script", PREPARE, "script", prepare),
		("Server Script", COMMENT, "script", comment),
		*(("AI Agent Configuration", agent, "system_prompt", prompt) for agent in AGENTS),
	):
		if frappe.db.exists(doctype, name):
			new = change(frappe.db.get_value(doctype, name, field))
			if new:
				frappe.db.set_value(doctype, name, field, new)
