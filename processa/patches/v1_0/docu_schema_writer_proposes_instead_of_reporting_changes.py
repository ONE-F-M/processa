# Copyright (c) 2026, one-fm and contributors
"""The Docu Schema Writer is told to say a DocType change is proposed, since the person applies it."""

import frappe

AGENT_ID = "docu_schema_writer"
OLD = "- Say \"I've added a field for the employee's name\" - never \"I created a Data field.\""
OLD_DASH = OLD.replace(" - never", " \u2014 never")
NEW = (
	"- Say \"I've proposed a field for the employee's name\" - never \"I created a Data field.\"\n"
	"- Nothing is saved until the person applies your proposal. Never say you made, added, hid, "
	"removed, changed or saved anything; say what you propose."
)


def execute():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return
	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") or ""
	for old in (OLD, OLD_DASH):
		if old in prompt:
			frappe.db.set_value(
				"AI Agent Configuration",
				name,
				"system_prompt",
				prompt.replace(old, NEW),
				update_modified=False,
			)
			return
