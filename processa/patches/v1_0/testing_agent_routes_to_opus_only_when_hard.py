"""The Testing Agent sends a pull request to Opus only when it is hard to test, and retries on Opus only when Sonnet struggled.

Measure the PR decides the tier after the triage, from the testable criteria, the size, the criteria that need a model or a
process map, accounts, payroll or stock paths, and the Work Item's previous run. Compute Verdict no longer escalates on a
failed sandbox call. The two agents get an effort. A stored text that lacks an expected line is left alone."""

import frappe

MEASURE = "Testing Agent: Measure the PR"
VERDICT = "Testing Agent: Compute Verdict"
EFFORT = {"Testing Agent - Sonnet": "Medium", "Testing Agent Opus": "High"}

OLD_RULES = r'''_risky = re.compile(r"(^|/)(patches/|hooks\.py$)|/doctype/[^/]+/[^/]+\.json$|payroll|accounts", re.I)
reasons = []
if story_points >= 5: reasons.append("story points " + str(story_points) + " >= 5")
if lines_changed > 450: reasons.append(str(lines_changed) + " lines changed > 450")
if len(paths) > 8: reasons.append(str(len(paths)) + " files > 8")
if criteria_count >= 6: reasons.append(str(criteria_count) + " criteria >= 6")
_hit = [p for p in paths if _risky.search(p or "")]
if _hit: reasons.append("risky path " + _hit[0])
'''
OLD_TIER = '''result["review_tier"] = "opus" if reasons else "sonnet"
result["routing_reason"] = ("Opus: " + "; ".join(reasons)) if reasons else "Sonnet: small, low-risk change"
'''
OLD_COUNT = 'criteria_count = task_data.get("criteria_count") or 0\n'

TIER_BLOCK = r'''
# Tier: Opus only for a pull request that is hard to test. Sonnet otherwise.
TESTABLE_MIN = 12
LINES_MAX = 1000
FILES_MAX = 15
_FOLDER = re.compile(r"(^|/)(accounts|payroll|stock)/", re.I)
_PROCESS_MAP = re.compile(r"\bprocess maps?\b", re.I)

_testable = [t for t in _tri if t["label"] in ("ui", "api", "needs_model")]
reasons = []
if len(_testable) >= TESTABLE_MIN: reasons.append(str(len(_testable)) + " testable criteria >= " + str(TESTABLE_MIN))
if lines_changed > LINES_MAX: reasons.append(str(lines_changed) + " lines changed > " + str(LINES_MAX))
if len(paths) > FILES_MAX: reasons.append(str(len(paths)) + " files changed > " + str(FILES_MAX))
for _t in _tri:
    if _t["label"] == "needs_model":
        reasons.append("criterion " + _t["id"] + " needs a real model answer")
        break
for _c in task_data.get("criteria") or []:
    _pm = re.match(r"^\s*(AC\s*\d+)", _c, re.I)
    if _pm and _PROCESS_MAP.search(_c):
        reasons.append("criterion " + re.sub(r"\s+", "", _pm.group(1)).upper() + " is about a process map")
        break
_hit = [p for p in paths if _FOLDER.search(p or "")]
if _hit: reasons.append("changes " + _hit[0])

_prev = ""
if task_data.get("work_item"):
    for _row in frappe.get_all("A2A Task", filters={"agent_configuration": ["like", "Testing Agent%"], "state": "completed", "request_payload": ["like", '%"' + task_data["work_item"] + '"%']}, fields=["request_payload", "result"], order_by="creation desc", limit_page_length=5):
        try:
            if (frappe.parse_json(_row.request_payload or "{}") or {}).get("work_item") != task_data["work_item"]:
                continue
            _last = frappe.parse_json(_row.result or "{}") or {}
        except ValueError:
            continue
        if "escalated to Opus once" in str(_last.get("routing_reason") or ""):
            _prev = "it was retried on Opus"
        elif [v for v in _last.get("verdict") or [] if v.get("result") == "Could not test" and v.get("reason_kind") == "agent_failure"]:
            _prev = "a criterion could not be tested because the agent failed"
        break
if _prev: reasons.append("the previous run of this Work Item struggled: " + _prev)

result["review_tier"] = "opus" if reasons else "sonnet"
result["routing_reason"] = ("Opus: " + "; ".join(reasons)) if reasons else "Sonnet: " + str(len(_testable)) + " testable criteria, " + str(lines_changed) + " lines, " + str(len(paths)) + " files"
'''

VERDICT_EDITS = (
	("# struggled (error, tool error, or half or more", "# struggled (error, or half or more"),
	("_tool_errors = 0\n", ""),
	(
		'''    for _row in frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name}, fields=["action", "state", "result", "creation"], order_by="creation desc", limit_page_length=60):
        if _row.state == "failed":
            _tool_errors += 1
''',
		"",
	),
	(
		'''    elif _tool_errors:
        _why_escalate = str(_tool_errors) + " sandbox call(s) failed"
''',
		"",
	),
)


def _replace(text, old, new):
	"""text with old replaced by new, once; None when old is not there exactly once."""
	return text.replace(old, new, 1) if text.count(old) == 1 else None


def measure(script):
	"""The Measure the PR script with the new tier rules, or None when it has them or lacks a line they replace."""
	if not script or "TESTABLE_MIN" in script:
		return None
	for old, new in ((OLD_RULES, ""), (OLD_TIER, ""), (OLD_COUNT, "")):
		script = _replace(script, old, new) if script else None
	return script + TIER_BLOCK if script else None


def verdict(script):
	"""The Compute Verdict script without the failed-sandbox-call escalation, or None."""
	if not script or "_tool_errors" not in script:
		return None
	for old, new in VERDICT_EDITS:
		script = _replace(script, old, new) if script is not None else None
	return script


def execute():
	_save("Server Script", MEASURE, "script", measure)
	_save("Server Script", VERDICT, "script", verdict)
	for name, effort in EFFORT.items():
		if not frappe.db.exists("AI Agent Configuration", name):
			continue
		if frappe.db.get_value("AI Agent Configuration", name, "effort"):
			continue
		frappe.db.set_value("AI Agent Configuration", name, "effort", effort)
		frappe.cache.delete_value("agent_config:" + frappe.db.get_value("AI Agent Configuration", name, "agent_id"))


def _save(doctype, name, field, change):
	if not frappe.db.exists(doctype, name):
		return
	new = change(frappe.db.get_value(doctype, name, field))
	if new:
		frappe.db.set_value(doctype, name, field, new)
