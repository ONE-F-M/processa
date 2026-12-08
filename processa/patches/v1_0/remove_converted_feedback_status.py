"""Converted is no longer a feedback status: those records become Reviewed and keep their eval_case link.

The eval_case link, not the status, now says a record became a test.
"""

import frappe


def execute():
	frappe.db.set_value(
		"AI Response Feedback",
		{"status": "Converted"},
		"status",
		"Reviewed",
		update_modified=False,
	)
