# Copyright (c) 2026, one-fm and contributors
"""The 'ProsAlly: Lib Step Context' library script exists. Its task is drawn on the canvas, not by this patch."""

from pathlib import Path

import frappe

LIBRARY = "ProsAlly: Lib Step Context"
DATA_FILE = Path(__file__).parent / "data" / "prosally_lib_step_context.py"


def execute():
	code = DATA_FILE.read_text()
	if not frappe.db.exists("Server Script", LIBRARY):
		frappe.get_doc(
			{"doctype": "Server Script", "name": LIBRARY, "script_type": "API", "script": code}
		).insert(ignore_permissions=True)  # patch: no user session
	elif frappe.db.get_value("Server Script", LIBRARY, "script") != code:
		frappe.db.set_value("Server Script", LIBRARY, "script", code)
