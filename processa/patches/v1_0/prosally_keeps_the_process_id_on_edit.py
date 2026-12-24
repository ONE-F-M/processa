"""A ProsAlly edit keeps the open map's process id instead of the compiler's Process_1."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

LIBRARY = "ProsAlly: Lib Map XML"
MARKER = "The compiler names every process Process_1"
ANCHOR = "\tmerged_xml, removed = _transfer_configuration(old_xml, new_xml, skip_ids)\n"
KEEP_ID = r"""	import re

	# The compiler names every process Process_1, so the open map's id is put back.
	ids = [re.search(r'<(?:\w+:)?process\b[^>]*?\sid="([^"]+)"', xml or "") for xml in (old_xml, new_xml)]
	if all(ids):
		new_xml = new_xml.replace(f'"{ids[1][1]}"', f'"{ids[0][1]}"')
"""
EDITS = ((ANCHOR, KEEP_ID + ANCHOR),)


def execute():
	if frappe.db.exists("Server Script", LIBRARY):
		apply_edits("Server Script", LIBRARY, "script", EDITS, MARKER)
