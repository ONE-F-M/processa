# Copyright (c) 2026, one-fm and contributors
"""The Docu schema library takes the check that rejects malformed HTML in an HTML field's options.

A site without the library is left alone, and a second run changes nothing.
"""

import frappe

from processa.patches.v1_0.docu_helpers_move_to_library import LIBRARY
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA


def execute():
	if not frappe.db.exists("Server Script", LIBRARY):
		return
	code = (DATA / "docu_lib_schema.py").read_text()
	if frappe.db.get_value("Server Script", LIBRARY, "script") != code:
		frappe.db.set_value("Server Script", LIBRARY, "script", code)
