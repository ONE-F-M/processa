# Copyright (c) 2026, one-fm and contributors
"""ProsAlly labels only gateway outcomes and rework loops, and can clear a label without removing the arrow.

Rewrites the process generator, modifier and operation writer prompts, then refreshes the libraries.
A prompt already carrying the change is skipped.
"""

import re

import frappe

from processa.patches.v1_0.prosally_operations_libraries_refresh import execute as refresh_libraries

MARK = "=== ARROW LABELS ==="
PLAIN_LABELS = re.compile(r',\s*"name":\s*"(?:Begin|Submitted|Decided|Done)"')
SCHEMA_LABEL = '"name": "Optional label on the arrow"'
SCHEMA_LABEL_NEW = '"name": "Only on a gateway outcome or a rework loop; leave every other arrow unnamed"'
CHECK_ANCHOR = '  ✓ No node has both multiple incoming AND multiple outgoing flows (except after normalisation)'
CHECK_NEW = CHECK_ANCHOR + "\n  ✓ No gateway has exactly one incoming and one outgoing flow"

FLOW_RULES = (
	f"\n\n{MARK}\n"
	"Label only gateway outcomes and rework loops. An arrow between two steps, or from a step to an event, has no name.\n"
	"No gateway with one incoming and one outgoing flow. A gateway either splits one path into several or merges several into one."
)
WRITER_OPERATION = (
	'- {"op": "rename", "id": "<arrow id>", "name": ""}  clears the label of an arrow and keeps the arrow. '
	"Use it when the request is to remove labels: one operation for each labelled arrow that does not leave a decision, "
	"and never a remove operation."
)
WRITER_ANCHOR = '- {"op": "rename", "id": "<id>", "name": "<new name>"}'


def labelled_flows_removed(text: str) -> str:
	"""Drops the names of the plain arrows in the one-shot example and the schema's invitation to label them."""
	return PLAIN_LABELS.sub("", text).replace(SCHEMA_LABEL, SCHEMA_LABEL_NEW)


def with_check(text: str) -> str:
	return text.replace(CHECK_ANCHOR, CHECK_NEW) if CHECK_NEW not in text else text


def rewritten(sub_agent_id: str, text: str) -> str:
	if sub_agent_id == "operation_writer":
		return text if WRITER_OPERATION in text else text.replace(WRITER_ANCHOR, WRITER_ANCHOR + "\n" + WRITER_OPERATION)
	if MARK in text:
		return text
	return with_check(labelled_flows_removed(text)).rstrip() + FLOW_RULES


def execute():
	for sub_agent_id in ("process_generator", "modifier", "operation_writer"):
		rows = frappe.get_all(
			"AI Agent Sub Prompt", filters={"parent": "prosally", "sub_agent_id": sub_agent_id}, pluck="name"
		)
		for name in rows:
			current = frappe.db.get_value("AI Agent Sub Prompt", name, "prompt_text") or ""
			updated = rewritten(sub_agent_id, current)
			if updated != current:
				frappe.db.set_value("AI Agent Sub Prompt", name, "prompt_text", updated, update_modified=False)
	refresh_libraries()
