# Copyright (c) 2026, one-fm and contributors
"""Docu keeps link_filters on a Link field, with no backend code.

'Docu: Link Filters' (docu_link_filters) is the API script DocuCanvas calls to check, save and read them. 'Docu: Lib
Schema' on the Docu map reads, diffs and validates the attribute for the agent. A site that has either is brought up to
date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Link Filters": ("docu_link_filters", "docu_link_filters.py"),
	"Docu: Lib Schema": ("docu_lib_schema", "docu_lib_schema.py"),
}


def execute():
	for name, (api_method, file_name) in SCRIPTS.items():
		code = (DATA / file_name).read_text()
		if not frappe.db.exists("Server Script", name):
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": name,
					"script_type": "API",
					"api_method": api_method,
					"script": code,
				}
			).insert(ignore_permissions=True)  # patch: the endpoint DocuCanvas calls for link filters
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
