"""Hides Authorization header values and GitHub tokens in Error Logs already stored."""

import frappe

from processa.ai_agent_security.screening.error_log import hide_credentials

MARKERS = ("Authorization", "ghp_", "gho_", "ghs_", "ghu_", "github_pat_")


def execute():
	error_logs = frappe.get_all(
		"Error Log",
		or_filters=[["error", "like", f"%{marker}%"] for marker in MARKERS],
		fields=["name", "error"],
	)
	for error_log in error_logs:
		hidden = hide_credentials(error_log.error)
		if hidden != error_log.error:
			frappe.db.set_value("Error Log", error_log.name, "error", hidden, update_modified=False)
