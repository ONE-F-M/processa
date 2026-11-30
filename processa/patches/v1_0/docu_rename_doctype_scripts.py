# Copyright (c) 2026, one-fm and contributors
"""Docu can rename a custom DocType (WI-003936) through two API Server Scripts, with no backend code.

'Docu: Preview Rename' (docu_preview_rename) lists what stands in the way and where the name is used. 'Docu: Rename
Doctype' (docu_rename_doctype) renames once the person has confirmed. DocuCanvas calls both over HTTP, where the map
engine's import_script does not exist, so each script is self-contained. A site that has them already is brought up to
date, and a second run changes nothing.
"""

from pathlib import Path

import frappe

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Preview Rename": ("docu_preview_rename", "docu_preview_rename.py"),
	"Docu: Rename Doctype": ("docu_rename_doctype", "docu_rename_doctype.py"),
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
