# Copyright (c) 2026, one-fm and contributors
"""The Technical Research Agent's five read-only tools, one API Server Script each.

A site that has them already is brought up to date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
TOOLS = {
	"find_prior_research": "Find Prior Research",
	"read_page": "Read Page",
	"search_code": "Search Code",
	"read_code_file": "Read Code File",
	"list_platform": "List Platform",
}


def execute():
	for tool, title in TOOLS.items():
		name = f"Technical Research Agent - Tool {title}"
		code = (DATA / f"technical_research_{tool}.py").read_text()
		if not frappe.db.exists("Server Script", name):
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": name,
					"script_type": "API",
					"api_method": f"technical_research_{tool}",
					"script": code,
				}
			).insert(ignore_permissions=True)  # patch: the Technical Research Agent's tool scripts
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
