"""A question about which maps call or link to this one is answered from the saved maps, or asks for a save."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

REPLIES = "ProsAlly: Lib Replies"

LINK_WORDS = r"senders?|hand-?offs?)"
MORE_LINK_WORDS = r"senders?|hand-?offs?|calls?\b|called by|links?\b)"

OTHER_MAPS = r"|dependenc)"
MORE_OTHER_MAPS = r"|(?:which|what) (?:saved )?(?:process )?maps|dependenc)"

REPLIES_EDITS = ((OTHER_MAPS, MORE_OTHER_MAPS), (LINK_WORDS, MORE_LINK_WORDS))


def execute():
	if frappe.db.exists("Server Script", REPLIES):
		apply_edits("Server Script", REPLIES, "script", REPLIES_EDITS, "(?:which|what) (?:saved )?")
