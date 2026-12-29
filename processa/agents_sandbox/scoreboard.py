"""A scoreboard of Testing Agent results by repository, week and cause.

It only reads: the A2A Tasks addressed to a Testing Agent (their request names the work item and the target app, their result holds the
verdict) and the Agent Sandbox Runs of the same process instance. Nothing is written and no run changes.

The cause of each criterion result is worked out here from what the verdict already says, not stored in it, because storing it would
change Compute Verdict, which is run behaviour:

    Pass                                       passed
    Fail                                       real_failure
    Could not test, reason_kind environment    environment          (missing data, setup, build)
    Could not test, reason_kind not_testable   not_testable_here
    Could not test, reason_kind agent_failure  agent_error          (no spec ran, all skipped, passes on the base too)
    ... and the run's sandbox container was lost   container_lost   (instead of agent_error)

A reason that says "no model in the sandbox" is not_testable_here: the Testing Agent skips with an "environment:" prefix for it, but
nothing can be done about it on the site. A Could not test without a reason_kind (an older verdict) is agent_error when its reason is
one of the run's own ("No spec ran", "skipped", "also passes on the base"), else not_testable_here."""

import json
import re
from collections import Counter, defaultdict
from datetime import datetime

import frappe
from frappe.utils import cint, flt

CAUSES = ("passed", "real_failure", "environment", "not_testable_here", "agent_error", "container_lost")
OWN_FAULT = ("agent_error", "container_lost")  # a "could not test" that is the run's own fault
LOST_STATES = ("stale", "timed_out")
OWN_REASON = re.compile(r"no spec ran|skipped|also passes on the base", re.I)
AGENT_LIKE = "Testing Agent%"


def cause_of(entry: dict, container_lost: bool = False) -> str:
	"""The cause code of one verdict entry."""
	result = (entry.get("result") or "").strip().lower()
	if result == "pass":
		return "passed"
	if result == "fail":
		return "real_failure"
	reason = str(entry.get("reason") or "")
	if "no model in the sandbox" in reason.lower():
		return "not_testable_here"
	kind = entry.get("reason_kind") or ""
	if not kind:
		kind = "agent_failure" if OWN_REASON.search(reason) else "not_testable"
	if kind == "environment":
		return "environment"
	if kind == "agent_failure":
		return "container_lost" if container_lost else "agent_error"
	return "not_testable_here"


def _json(text) -> dict:
	try:
		value = json.loads(text or "{}")
	except ValueError:
		return {}
	return value if isinstance(value, dict) else {}


def _repository(request: dict) -> str:
	"""The target app, else the repository named by the pull request URL, else "unknown"."""
	if request.get("target_app"):
		return str(request["target_app"])
	match = re.search(r"github\.com/[^/]+/([^/]+)/pull/", str(request.get("pr_url") or ""))
	return match.group(1) if match else "unknown"


def _week(when) -> str:
	year, week, _ = (when if isinstance(when, datetime) else datetime.fromisoformat(str(when))).isocalendar()
	return f"{year}-W{week:02d}"


def _reason_key(entry: dict) -> str:
	return re.sub(r"\s+", " ", str(entry.get("reason") or "(no reason given)")).strip()[:140]


def build(tasks: list, lost_instances: set, top: int = 10) -> dict:
	"""The scoreboard for tasks ({creation, instance, request_payload, result}); lost_instances are process instances whose sandbox
	container was lost."""
	groups = defaultdict(Counter)
	reasons = defaultdict(lambda: {"count": 0, "work_items": set()})
	for task in tasks:
		request, verdict = _json(task.get("request_payload")), _json(task.get("result")).get("verdict") or []
		lost = task.get("instance") in lost_instances
		for entry in verdict:
			if not isinstance(entry, dict):
				continue
			cause = cause_of(entry, lost)
			group = groups[(_repository(request), _week(task["creation"]))]
			group["total"] += 1
			group[cause] += 1
			group["pass" if cause == "passed" else "fail" if cause == "real_failure" else "could_not_test"] += 1
			if cause != "passed":
				row = reasons[(cause, _reason_key(entry))]
				row["count"] += 1
				if request.get("work_item"):
					row["work_items"].add(str(request["work_item"]))
	rows = []
	for (repository, week), c in sorted(groups.items()):
		own = sum(c[k] for k in OWN_FAULT)
		rows.append({"repository": repository, "week": week, "total": c["total"], "pass": c["pass"], "fail": c["fail"],
			"could_not_test": c["could_not_test"], **{k: c[k] for k in CAUSES}, "could_not_test_own": own,
			"could_not_test_own_share": round(own / c["could_not_test"], 3) if c["could_not_test"] else None})
	common = sorted(reasons.items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:top]
	all_cnt = sum(r["could_not_test"] for r in rows)
	all_own = sum(r["could_not_test_own"] for r in rows)
	return {"rows": rows, "could_not_test_own_share": round(all_own / all_cnt, 3) if all_cnt else None,
		"common_reasons": [{"cause": cause, "reason": reason, "count": v["count"], "work_items": sorted(v["work_items"])}
			for (cause, reason), v in common]}


def cost_by_group(tasks: list, runs: list) -> dict:
	"""(repository, week) -> {"cost", "tokens"}: the AI Agent Runs of each task's process instance, summed."""
	group_of = {t["instance"]: (_repository(_json(t.get("request_payload"))), _week(t["creation"])) for t in tasks if t.get("instance")}
	totals = defaultdict(lambda: {"cost": 0.0, "tokens": 0})
	for run in runs:
		group = group_of.get(run.get("instance"))
		if group:
			totals[group]["cost"] += flt(run.get("estimated_cost"))
			totals[group]["tokens"] += cint(run.get("total_tokens"))
	return dict(totals)


def _tasks(days: int) -> list:
	since = frappe.utils.add_days(frappe.utils.nowdate(), -int(days))
	return _tasks_where([["creation", ">=", since]])


def _tasks_where(filters: list) -> list:
	return frappe.get_all(
		"A2A Task", filters=[["agent_configuration", "like", AGENT_LIKE], *filters],
		fields=["name", "creation", "instance", "request_payload", "result"],
	)


def weekly_summary(rows: list, start, end) -> str:
	"""The message for one week's scoreboard rows, warning first when too much could not be tested."""
	passed, failed, untested = (sum(r[k] for r in rows) for k in ("pass", "fail", "could_not_test"))
	total = passed + failed + untested
	lines = []
	if untested * 4 > total:
		lines.append(f"More than 1 in 4 criteria were Could not test ({untested} of {total}).")
	lines += [f"Testing Agent results, {start} to {end}", f"Pass: {passed}", f"Fail: {failed}", f"Could not test: {untested}"]
	return "<br>".join(lines)


def send_weekly_summary():
	"""Email last week's counts, Monday to Sunday, to the addresses in Processa Settings."""
	recipients = frappe.db.get_single_value("Processa Settings", "testing_report_recipients")
	if not recipients:
		return
	today = frappe.utils.getdate()
	monday = frappe.utils.add_days(today, -today.weekday())
	start, end = frappe.utils.add_days(monday, -7), frappe.utils.add_days(monday, -1)
	rows = build(_tasks_where([["creation", ">=", start], ["creation", "<", monday]]), set())["rows"]
	frappe.sendmail(
		recipients=frappe.utils.split_emails(recipients),
		subject=f"Testing Agent results, {start} to {end}",
		message=weekly_summary(rows, start, end),
	)


def _scoreboard(days: int, top: int) -> tuple:
	tasks = _tasks(days)
	instances = [t["instance"] for t in tasks if t.get("instance")]
	lost, runs = set(), []
	if instances:
		lost = set(frappe.get_all("Agent Sandbox Run", filters={"caller_instance": ["in", instances], "state": ["in", LOST_STATES]},
			pluck="caller_instance"))
		runs = frappe.get_all("AI Agent Run", filters={"instance": ["in", instances]}, fields=["instance", "estimated_cost", "total_tokens"])
	return build(tasks, lost, int(top)), cost_by_group(tasks, runs)


@frappe.whitelist()
def get_scoreboard(days: int = 90, top: int = 10) -> dict:
	"""The scoreboard for Testing Agent tasks created in the last `days` days."""
	frappe.only_for("System Manager")
	return _scoreboard(days, top)[0]


def scoreboard_with_cost(days: int = 90, top: int = 10) -> dict:
	"""The scoreboard with each row's cost and tokens added."""
	frappe.only_for("System Manager")
	data, costs = _scoreboard(days, top)
	for row in data["rows"]:
		row.update(costs.get((row["repository"], row["week"]), {"cost": 0.0, "tokens": 0}))
	return data


def print_report(days: int = 90):
	"""Plain-text scoreboard: bench --site <site> execute processa.agents_sandbox.scoreboard.print_report"""
	frappe.set_user("Administrator")
	data = get_scoreboard(days)
	cols = ("repository", "week", "total", "pass", "fail", *CAUSES[1:], "could_not_test_own")
	print("\t".join(cols))
	for row in data["rows"]:
		print("\t".join(str(row[c]) for c in cols))
	print(f"could_not_test_own share: {data['could_not_test_own_share']}")
	for r in data["common_reasons"]:
		print(f"{r['count']:>4}  {r['cause']:<18} {r['reason']}  [{', '.join(r['work_items'])}]")
