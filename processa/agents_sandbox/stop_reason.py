"""Why an agent run stopped and who acts next, read from the AI Agent Run and Agent Sandbox Run rows, never from model prose."""

import re

import frappe

DETAILS = {
	"tool-call limit reached": "the agent used all its tool calls before it finished",
	"model timed out": "the model did not answer in time",
	"assertions rejected three times": "the Assertion Checker rejected the assertions three times",
	"sandbox container lost": "the sandbox container was lost",
	"no spec written": "no spec was written",
	"spec also passes on the base": "its changed-behavior spec also passes on the base code, so it does not prove the change",
}
OTHER = "other"
ACTIONS = {
	"agent_failure": "Run the test again, and tell Kartik if it stops the same way twice.",
	"environment": "Fix the sandbox setup or the seed data, then run the test again.",
	"not_testable": "Check the criterion by hand.",
}
CODES = {"TURN_CAP_REACHED": "tool-call limit reached", "TIMEOUT": "model timed out"}
SETUP_ACTIONS = ("prepare_site", "checkout_pr_head")
LOST_STATES = ("stale", "timed_out")
CHECKER_STEP = "assertion_checker"
REJECTIONS = 3
_TIMED_OUT = re.compile(r"\b(timed out|timeout)\b", re.I)
_REJECTED = re.compile(r"REJECTED\s*\|\s*(AC\s*\d+)", re.I)


def plain(detail: str) -> str:
	"""The sentence for a reason_detail from the fixed list."""
	return "Stopped because " + DETAILS[detail] + "."


def run_facts(instance: str, replay_errors=None) -> dict:
	"""What the run records say about how the run of this process instance ended."""
	model = frappe.get_all(
		"AI Agent Run",
		filters={"instance": instance, "status": "Error", "bpmn_id": ["!=", CHECKER_STEP]},
		fields=["error_code", "error_message", "bpmn_label", "bpmn_id"],
		order_by="creation desc",
		limit_page_length=1,
	)
	sandbox = frappe.get_all(
		"Agent Sandbox Run",
		filters={"caller_instance": instance},
		fields=["action", "state", "error_message"],
		order_by="creation asc",
		limit_page_length=1000,
	)
	checker = frappe.get_all(
		"AI Agent Run",
		filters={"instance": instance, "bpmn_id": CHECKER_STEP},
		fields=["final_output"],
		limit_page_length=100,
	)
	rejections = {}
	for run in checker:
		for criterion in {re.sub(r"\s+", "", m).upper() for m in _REJECTED.findall(run.final_output or "")}:
			rejections[criterion] = rejections.get(criterion, 0) + 1
	latest_setup = {r.action: r for r in sandbox if r.action in SETUP_ACTIONS}
	setup = [r for r in latest_setup.values() if r.state == "failed"]
	return {
		"model": model[0] if model else None,
		"lost": any(r.state in LOST_STATES for r in sandbox),
		"setup_error": (setup[-1].action, setup[-1].error_message or "") if setup else None,
		"spec_written": any(r.action == "write_spec" for r in sandbox),
		"rejections": rejections,
		"last_step": sandbox[-1].action
		if sandbox
		else (model[0].bpmn_label or model[0].bpmn_id if model else ""),
		"replay_errors": list(replay_errors or []),
		"has_records": bool(sandbox or model or checker),
	}


def model_detail(model) -> str:
	"""The reason_detail for a failed model step, or "" when its code is not in the fixed list."""
	if not model:
		return ""
	if model.error_code in CODES:
		return CODES[model.error_code]
	return "model timed out" if _TIMED_OUT.search(model.error_message or "") else ""


def explain(facts: dict, criterion_id: str, own_reason: str) -> tuple:
	"""(reason_kind, reason_detail, reason) for a criterion that was not tested because the run did not do its part."""
	if facts.get("setup_error"):
		action, error = facts["setup_error"]
		return "environment", "", f"The test site could not be set up ({action}): {error[:300]}"
	detail = (
		"sandbox container lost"
		if facts.get("lost")
		else model_detail(facts.get("model"))
		or (
			"assertions rejected three times"
			if facts.get("rejections", {}).get(criterion_id, 0) >= REJECTIONS
			else ""
		)
		or ("" if facts.get("spec_written", True) else "no spec written")
	)
	if detail:
		return "agent_failure", detail, plain(detail)
	raw = facts.get("model")
	extra = f" The run stopped with {raw.error_code}: {(raw.error_message or '')[:300]}" if raw else ""
	extra += (" Re-test: " + "; ".join(facts["replay_errors"])[:300]) if facts.get("replay_errors") else ""
	return "agent_failure", OTHER, own_reason + extra


def no_report_text(a2a_task: str, label: str, verdict=None) -> str:
	"""The result text for a run that ended with no report: the last step that ran and why it stopped."""
	instance = frappe.db.get_value("A2A Task", a2a_task, "instance")
	facts = run_facts(instance) if instance else {}
	if not facts.get("has_records"):
		return f"The run records could not be read. Run id: {instance or a2a_task}."
	if facts["setup_error"]:
		reason = (
			f"the test site could not be set up ({facts['setup_error'][0]}): {facts['setup_error'][1][:300]}"
		)
	elif facts["lost"]:
		reason = DETAILS["sandbox container lost"]
	elif facts["model"]:
		detail = model_detail(facts["model"])
		reason = (
			DETAILS[detail]
			if detail
			else f"{facts['model'].error_code}: {(facts['model'].error_message or '')[:300]}"
		)
	elif verdict:
		return f"The {label} ran no test: no criterion could be tested here."
	else:
		reason = "no error was recorded"
	return f"The {label} stopped after {facts['last_step'] or 'its first step'}: {reason}."


def work_item_lines(work_item: str, verdict: list, overall: str) -> str:
	"""HTML lines for the Work Item comment of a run that needs a person: the reasons, the assignee and what to do next."""
	if overall not in ("Could not test", "Error"):
		return ""
	rows = [v for v in verdict if v.get("result") == "Could not test"]
	kinds = [v.get("reason_kind") for v in rows]
	kind = next((k for k in ("agent_failure", "environment", "not_testable") if k in kinds), "agent_failure")
	lines = [
		"<br>"
		+ frappe.utils.escape_html(
			re.sub(r"^\s*(AC\s*\d+).*$", r"\1", str(v.get("criterion") or ""), flags=re.S)
		)
		+ ": "
		+ frappe.utils.escape_html(str(v.get("reason") or "")[:200])
		for v in rows[:5]
	]
	assignee = frappe.db.get_value("Work Item", work_item, "assignee_user")
	who = frappe.utils.get_fullname(assignee) if assignee else "The Work Item has no assignee"
	return "".join(lines) + f"<br>{frappe.utils.escape_html(who)}: {ACTIONS[kind]}"
