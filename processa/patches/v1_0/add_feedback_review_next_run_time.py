# Copyright (c) 2026, one-fm and contributors
"""The "AI Feedback Review - Next Run Time" API Server Script used by the AI Response Feedback Handling map.

It writes next_run_at, the next 05:00 UTC, for the map's review timer. A site that has it already is brought up
to date, and a second run changes nothing. This patch does not touch the map: the map is imported by hand.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
NAME = "AI Feedback Review - Next Run Time"
API_METHOD = "feedback_review_next_run_time"


def execute():
	code = (DATA / "feedback_review_next_run_time.py").read_text()
	if not frappe.db.exists("Server Script", NAME):
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": NAME,
				"script_type": "API",
				"api_method": API_METHOD,
				"script": code,
			}
		).insert(ignore_permissions=True)  # patch: the feedback review map's timer script
	elif frappe.db.get_value("Server Script", NAME, "script") != code:
		frappe.db.set_value("Server Script", NAME, "script", code)
