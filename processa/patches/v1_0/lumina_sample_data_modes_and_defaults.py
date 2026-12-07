"""The sample data tool applies user-specified values to every document that has the field, and General Chat gets the auto and manual mode rules."""

import frappe

from processa.patches.v1_0.add_lumina_sample_data_tool import AGENT_ID, upsert_tool_script

MARKER = "SAMPLE DATA - MODES"

MODES_PROMPT = """

SAMPLE DATA - MODES:
- Automatic mode (the user says "run automatically"): fill every mandatory field with a dummy value derived from the `get_doctype_schema` field type, taking Link values from existing records through `get_list`, and carry on without asking. When a workflow condition would block the record, use `direct` set to true and set the status you want in the insert.
- Manual mode (the default): when you cannot derive a mandatory field, such as a payment date, pause and ask for that one value, once for all the records.
- When the user gives a value (for example "payment date should be 20 November for all records"), pass it in `defaults` on every `create_sample_documents` call, for every linked document type. The tool applies it to each document that has that field, so do not ask for it again."""


def execute():
	upsert_tool_script()
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return

	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") or ""
	if MARKER in prompt:
		return

	frappe.db.set_value("AI Agent Configuration", name, "system_prompt", prompt.rstrip() + MODES_PROMPT)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
