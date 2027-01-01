# Copyright (c) 2026, one-fm and contributors
"""ProsAlly plans only what a diagram holds, says the rest before approval, and reports it in plain words."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_plan_limits.py"
MARKER = "WHAT A DIAGRAM HOLDS"

PLAN_RULE = """

=== WHAT A DIAGRAM HOLDS ===
A diagram change can add, remove, rename and move steps, decisions, events, lanes and paths, set conditions and default paths, user task buttons, timers and step documentation.
It cannot create form fields, make a field mandatory, fill a field automatically, change who may read, write or delete records, or create a DocType, a Frappe Workflow record or a report.
Never put any of those in "intro", "steps" or "settings". List each in "summary" under "elsewhere" as one short line a person can copy, saying what to set up and where, for example "Closing Note: make it mandatory on the form (Customize Form)".
"""
ELSEWHERE_KEY = (
	'"settings": [',
	'"elsewhere": ["what must be set up outside the diagram, or empty"], "settings": [',
)

WRITER_RULES = (
	"\nHow removing works:",
	'- In "skipped", write a short status in your own words, such as "Closing Note mandatory: set this on the form". Never copy the person\'s sentence.\n'
	"- When the request allows something the diagram says is blocked, also rename the steps and events and replace the documentation that say it is blocked.\n"
	"- A step or event name is a few words. Explanations go in documentation, never in a name.\n"
	"\nHow removing works:",
)

_WORD = '_element_words().get(known.get({0}, ("", ""))[0], {0})'
REPLY_EDITS = (
	(
		"\tif isinstance(summary, dict):\n\t\tsummary = _confirmation_text(summary)\n",
		"\tif isinstance(summary, dict):\n"
		'\t\tsummary = "\\n\\n".join(filter(None, (_confirmation_text(summary), _elsewhere_text(summary))))\n',
	),
	(
		'quoted(known.get(source, ("", source))[1] or source)',
		'quoted(known.get(source, ("", ""))[1] or ' + _WORD.format("source") + ")",
	),
	(
		'quoted(known.get(target, ("", target))[1] or target)',
		'quoted(known.get(target, ("", ""))[1] or ' + _WORD.format("target") + ")",
	),
	(
		'"Made {0} the default path."',
		'"Made {0} the default path, used when no other condition matches. Tell me if it should be another."',
	),
	(
		'"Made the path from {0} to {1} the default path."',
		'"Made the path from {0} to {1} the default path, used when no other condition matches. Tell me if it should be another."',
	),
	(
		'documents = (turn or {}).get("dms_documents") or []\n',
		'documents = _related_documents((turn or {}).get("dms_documents") or [], turn or {})\n',
	),
)


def reply_edits() -> tuple:
	functions = (DATA / FUNCTIONS).read_text().lstrip()
	return (("def join_confirmation(", functions + "def join_confirmation("), *REPLY_EDITS)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", reply_edits(), "def _elsewhere_text(")
	for sub_agent_id in ("intent_classifier", "intent_classifier_2", "confirmer"):
		append_rule(agent, sub_agent_id)
	edit_prompt(agent, "operation_writer", (WRITER_RULES,), "Never copy the person's sentence")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def append_rule(agent: str, sub_agent_id: str) -> None:
	row = frappe.db.get_value(
		"AI Agent Sub Prompt", {"parent": agent, "sub_agent_id": sub_agent_id}, ["name", "prompt_text"]
	)
	if not row or MARKER in (row[1] or ""):
		return
	text = (row[1] or "").replace(*ELSEWHERE_KEY) + PLAN_RULE
	frappe.db.set_value("AI Agent Sub Prompt", row[0], "prompt_text", text)
