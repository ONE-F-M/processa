# Copyright (c) 2026, one-fm and contributors
"""ProsAlly checks the finished map before its reply claims the change is made."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_change_completeness.py"
ANCHOR = "def _element_label("
TOOL = "ProsAlly \u2013 Tool Modify Process v2"
TOOL_ANCHOR = "if _phased:\n    _libs = "
# Wraps the tool's own update_turn, since a turn refuses a second output once it is answered.
CHECK = """def _checked_write(conversation, write=update_turn, before=current_xml, load=import_script, asked=_layout_text, **kwargs):
    done = kwargs.get("output") or {}
    if done.get("bpmn_xml"):
        links = load("ProsAlly: Lib Context").process_links_for_turn(conversation)
        replies = load("ProsAlly: Lib Replies")
        done["response"] = replies.checked_reply(done["response"], before, done["bpmn_xml"], "error" not in links, asked)
    return write(conversation, **kwargs)


update_turn = _checked_write

"""


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	functions = (DATA / FUNCTIONS).read_text().lstrip()
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Replies",
		"script",
		((ANCHOR, functions + ANCHOR),),
		"def checked_reply(",
	)
	apply_edits("Server Script", TOOL, "script", ((TOOL_ANCHOR, CHECK + TOOL_ANCHOR),), "_checked_write")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
