# Copyright (c) 2026, one-fm and contributors
"""Docu can rename a custom DocType through four API Server Scripts, with no backend code.

'Docu: Preview Rename' lists what stands in the way and where the name is used. 'Docu: Rename Doctype' checks and
queues the rename once the person has confirmed; 'Docu: Run Rename' does it on the long queue and 'Docu: Rename
Status' reports it. A site that has them already is brought up to date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Preview Rename": ("docu_preview_rename", "docu_preview_rename.py"),
	"Docu: Rename Doctype": ("docu_rename_doctype", "docu_rename_doctype.py"),
	"Docu: Run Rename": ("docu_run_rename", "docu_run_rename.py"),
	"Docu: Rename Status": ("docu_rename_status", "docu_rename_status.py"),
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
			).insert(ignore_permissions=True)  # patch: the endpoints DocuCanvas calls to rename a DocType
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
