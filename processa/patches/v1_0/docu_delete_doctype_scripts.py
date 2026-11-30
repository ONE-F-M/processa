# Copyright (c) 2026, one-fm and contributors
"""Docu can delete a custom DocType (WI-003935) through two API Server Scripts, with no backend code.

'Docu: Preview Delete' (docu_preview_delete) lists what would be lost and what still uses the DocType. 'Docu: Delete
Doctype' (docu_delete_doctype) deletes once the person has confirmed the data loss. DocuCanvas calls both over HTTP,
where the map engine's import_script does not exist, so each script is self-contained. A site that has them already is
brought up to date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Preview Delete": ("docu_preview_delete", "docu_preview_delete.py"),
	"Docu: Delete Doctype": ("docu_delete_doctype", "docu_delete_doctype.py"),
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
			).insert(ignore_permissions=True)  # patch: the endpoints DocuCanvas calls to delete a DocType
		elif frappe.db.get_value("Server Script", name, "script") != code:
			frappe.db.set_value("Server Script", name, "script", code)
