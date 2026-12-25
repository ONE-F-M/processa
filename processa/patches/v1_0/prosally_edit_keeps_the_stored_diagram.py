# Copyright (c) 2026, one-fm and contributors
"""ProsAlly's Lib Map XML is copied from its data file, so an edit keeps every shape and line the map already draws.

A site without the library is left alone, and a run on a site that already has the text changes nothing.
"""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA

LIBRARY = "ProsAlly: Lib Map XML"
DATA_FILE = "prosally_lib_map_xml.py"


def execute():
	if not frappe.db.exists("Server Script", LIBRARY):
		return
	code = (DATA / DATA_FILE).read_text()
	if frappe.db.get_value("Server Script", LIBRARY, "script") != code:
		frappe.db.set_value("Server Script", LIBRARY, "script", code)
