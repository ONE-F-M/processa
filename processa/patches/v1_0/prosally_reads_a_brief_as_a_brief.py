# Copyright (c) 2026, one-fm and contributors
"""'ProsAlly: Lib Context' and 'Lib Replies' are copied from their data files.

A site without a library is left alone, and a second run changes nothing.
"""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA

LIBRARIES = {
	"ProsAlly: Lib Context": "prosally_lib_context.py",
	"ProsAlly: Lib Replies": "prosally_lib_replies.py",
}


def execute():
	for library, data_file in LIBRARIES.items():
		if not frappe.db.exists("Server Script", library):
			continue
		code = (DATA / data_file).read_text()
		if frappe.db.get_value("Server Script", library, "script") != code:
			frappe.db.set_value("Server Script", library, "script", code)
