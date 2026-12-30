"""An overlap question that names no shape gets the overlap answer, not a refusal."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

CLASSIFY = "ProsAlly – Tool Classify Intent v2"
REPLIES = "ProsAlly: Lib Stage Replies"

EXPLAIN_ONLY = '    if intent == "EXPLAIN" and _stage_lib.overlap_reply('
ALSO_REFUSED = '    if intent in ("EXPLAIN", "IRRELEVANT") and _stage_lib.overlap_reply('

NOTHING_NAMED = '\tif not subjects or not (flagged or "element" in error_text.lower()):\n'
NOTHING_OVERLAPS = '''\tif not subjects and not flagged and "shape" in error_text.lower():
\t\treturn {"intent": "CLARIFY", "response": frappe._("The checker finds no overlapping shapes in this diagram.")}
''' + NOTHING_NAMED


def execute():
	if frappe.db.exists("Server Script", CLASSIFY):
		apply_edits("Server Script", CLASSIFY, "script", ((EXPLAIN_ONLY, ALSO_REFUSED),), '("EXPLAIN", "IRRELEVANT")')
	if frappe.db.exists("Server Script", REPLIES):
		apply_edits("Server Script", REPLIES, "script", ((NOTHING_NAMED, NOTHING_OVERLAPS),), "no overlapping shapes")
