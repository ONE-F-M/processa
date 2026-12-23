# Copyright (c) 2026, one-fm and contributors
"""A message that asks for other changes besides a lint fix keeps them.

Copies 'ProsAlly: Lib Context' from its data file and edits the Classify Intent and Modify Process scripts in
place. A script already carrying the change is skipped, and one whose anchors moved is logged and left.
"""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

LIBRARY = "ProsAlly: Lib Context"

CLASSIFY_SPLIT = (
	"    if _ctx_lib.lint_fix_requested(_scope_texts):\n",
	"""    lint_also = None
    if _ctx_lib.lint_fix_requested(_scope_texts) and not _ctx_lib.lint_only(_scope_texts):
        lint_also = _xml_lib.lint_findings(current_xml, turn.get("lint_issues") or [], turn.get("scope_id", ""))
    elif _ctx_lib.lint_fix_requested(_scope_texts):
""",
)
CLASSIFY_PART = (
	"    if scope and not convert:\n",
	r"""    if lint_also:
        _parts.append("The message asks for other changes as well as fixing lint findings. Classify it by those other changes, and never as AMBIGUOUS because of the findings.")
        if lint_also["fix"]:
            _parts.append("Include fixing these findings in the summary:\n" + _replies.lint_prompt(lint_also))
        if lint_also["left"]:
            _parts.append("Say in the summary that these will not be changed and why:\n" + _replies.no_lint_fix_reply(lint_also))
    if scope and not convert:
""",
)
MODIFY_SPLIT = (
	"if _ctx_lib.lint_fix_requested(_scope_texts):\n",
	"""lint_also = None
if _ctx_lib.lint_fix_requested(_scope_texts) and not _ctx_lib.lint_only(_scope_texts):
    lint_also = _xml_lib.lint_findings(current_xml, turn.get("lint_issues") or [], turn.get("scope_id", ""))
elif _ctx_lib.lint_fix_requested(_scope_texts):
""",
)
MODIFY_PROMPT = (
	'if lint_fix and lint_fix["fix"]:\n',
	r"""if lint_also and lint_also["fix"]:
    initial_prompt = initial_prompt + "\n\nAs well as the changes asked for, fix these lint findings:\n" + _replies.lint_prompt(lint_also)
if lint_fix and lint_fix["fix"]:
""",
)
MODIFY_REPLY = (
	'        if lint_fix:\n            if not _changed and lint_fix["fix"]:\n',
	r"""        if lint_also and lint_also["left"]:
            _reply = _reply + "\n\n" + _replies.no_lint_fix_reply(lint_also)
        if lint_fix:
            if not _changed and lint_fix["fix"]:
""",
)

# Server Script name pattern -> edits.
SCRIPTS = {
	"ProsAlly%Tool Classify Intent": (CLASSIFY_SPLIT, CLASSIFY_PART),
	"ProsAlly%Tool Modify Process": (MODIFY_SPLIT, MODIFY_PROMPT, MODIFY_REPLY),
}


def execute():
	if not frappe.db.exists("Server Script", LIBRARY):
		return
	code = (DATA / "prosally_lib_context.py").read_text()
	if frappe.db.get_value("Server Script", LIBRARY, "script") != code:
		frappe.db.set_value("Server Script", LIBRARY, "script", code)
	for pattern, edits in SCRIPTS.items():
		name = frappe.db.get_value("Server Script", {"name": ["like", pattern]}, "name")
		if name:
			apply_edits("Server Script", name, "script", edits, "lint_also")
