# Copyright (c) 2026, one-fm and contributors
"""The Feedback Review Agent's nine read-only tools, one API Server Script each, named after the tool.

A site that has them already is brought up to date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
TOOLS = (
	"get_feedback_details",
	"get_agent_setup",
	"get_server_script",
	"read_code_file",
	"list_code_files",
	"search_code",
	"recent_commits",
	"recent_map_changes",
	"search_work_items",
)


def execute():
	for tool in TOOLS:
		name = f"AI Feedback Review Tool - {tool}"
		code = (DATA / f"feedback_review_{tool}.py").read_text()
		if not frappe.db.exists("Server Script", name):
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": name,
					"script_type": "API",
					"api_method": f"feedback_review_{tool}",
					"script": code,
				}
			).insert(ignore_permissions=True)  # patch: the Feedback Review Agent's tool scripts
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
