import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt

from processa.agents_sandbox import scoreboard

DEFAULT_DAYS = 30
CAUSE_LABELS = {
	"real_failure": "Real Failure",
	"environment": "Environment",
	"not_testable_here": "Not Testable Here",
	"agent_error": "Agent Error",
	"container_lost": "Container Lost",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = scoreboard.scoreboard_with_cost(cint(filters.days) or DEFAULT_DAYS)
	rows = [row_for(r) for r in data["rows"] if not filters.repository or r["repository"] == filters.repository]
	return get_columns(), rows, reasons_message(data["common_reasons"]), None, summary_for(rows)


def row_for(row: dict) -> dict:
	return {
		**row,
		"own_share": flt(row["could_not_test_own_share"]) * 100,
		"cost": round(flt(row.get("cost")), 3),
	}


def summary_for(rows: list) -> list:
	not_tested = sum(r["could_not_test"] for r in rows)
	own = sum(r["could_not_test_own"] for r in rows)
	return [
		{"label": _("Criteria"), "value": sum(r["total"] for r in rows), "indicator": "blue"},
		{"label": _("Passed"), "value": sum(r["passed"] for r in rows), "indicator": "green"},
		{
			"label": _("Could Not Test, Run's Own Fault"),
			"value": f"{round(own * 100 / not_tested)}%" if not_tested else "0%",
			"indicator": "red" if own else "green",
		},
		{"label": _("Cost (USD)"), "value": round(sum(r["cost"] for r in rows), 2), "indicator": "blue"},
	]


def reasons_message(reasons: list) -> str:
	if not reasons:
		return ""
	items = "".join(
		"<li>{count} x {cause}: {reason} ({items})</li>".format(
			count=r["count"],
			cause=escape_html(_(CAUSE_LABELS.get(r["cause"], r["cause"]))),
			reason=escape_html(r["reason"]),
			items=escape_html(", ".join(r["work_items"])),
		)
		for r in reasons
	)
	return f"<b>{_('Most Common Reasons')}</b><ul>{items}</ul>"


def get_columns():
	count = {"fieldtype": "Int", "width": 90}
	return [
		{"fieldname": "repository", "label": _("Repository"), "fieldtype": "Data", "width": 170},
		{"fieldname": "week", "label": _("Week"), "fieldtype": "Data", "width": 90},
		{"fieldname": "total", "label": _("Criteria"), **count},
		{"fieldname": "passed", "label": _("Passed"), **count},
		{"fieldname": "real_failure", "label": _("Failed"), **count},
		{"fieldname": "could_not_test", "label": _("Could Not Test"), "fieldtype": "Int", "width": 120},
		{"fieldname": "environment", "label": _("Environment"), "fieldtype": "Int", "width": 110},
		{"fieldname": "not_testable_here", "label": _("Not Testable Here"), "fieldtype": "Int", "width": 130},
		{"fieldname": "agent_error", "label": _("Agent Error"), "fieldtype": "Int", "width": 110},
		{"fieldname": "container_lost", "label": _("Container Lost"), "fieldtype": "Int", "width": 120},
		{"fieldname": "own_share", "label": _("Run's Own Fault"), "fieldtype": "Percent", "width": 130},
		{"fieldname": "tokens", "label": _("Tokens"), "fieldtype": "Int", "width": 100},
		{"fieldname": "cost", "label": _("Cost (USD)"), "fieldtype": "Float", "precision": 3, "width": 110},
	]
