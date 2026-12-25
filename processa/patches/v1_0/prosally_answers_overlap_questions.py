"""ProsAlly answers an overlap question from the shape positions, even when the model calls it an explanation."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

CLASSIFY = "ProsAlly – Tool Classify Intent v2"

OVERWRITE = "    # An overwrite that would discard configured shapes still asks, so its warning is seen.\n"
OVERLAP_FIRST = r'''    if intent == "EXPLAIN" and _stage_lib.overlap_reply(current_xml, message, turn.get("lint_issues") or []):
        intent = "DIAGNOSE"
''' + OVERWRITE

CLASSIFY_EDITS = ((OVERWRITE, OVERLAP_FIRST),)


def execute():
	if frappe.db.exists("Server Script", CLASSIFY):
		apply_edits("Server Script", CLASSIFY, "script", CLASSIFY_EDITS, "_stage_lib.overlap_reply(")
