# Copyright (c) 2026, one-fm and contributors
"""Docu keeps Document Links (the connections panel) on a DocType, with no backend code.

'Docu: Document Links' (docu_document_links) is the API script DocuCanvas calls to check, preview, save and read them. A
site that has it is brought up to date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Document Links": ("docu_document_links", "docu_document_links.py"),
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
			).insert(ignore_permissions=True)  # patch: the endpoint DocuCanvas calls for document links
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
