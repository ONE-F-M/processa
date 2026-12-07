"""The sample data tool fills mandatory attachment fields with a generated PDF or the user's file, and General Chat gets the rules for it."""

import frappe

from processa.patches.v1_0.add_lumina_sample_data_tool import AGENT_ID, upsert_tool_script

MARKER = "SAMPLE DATA - ATTACHMENTS"

ATTACHMENT_PROMPT = """

SAMPLE DATA - ATTACHMENTS:
- Never ask the user for a file to satisfy a mandatory attachment field. `create_sample_documents` generates a minimal valid PDF, saves it to the file manager and links it to the document.
- When the user supplies a file (for example "use this PDF for all work permits"), pass its file URL as `attachment_url` and the tool uses it instead of the dummy.
- When an attachment is mandatory only through a workflow condition, name the field in `attach_fields` and use `direct` set to true, so the attachment is set in the insert and no workflow runs."""


def execute():
	upsert_tool_script()
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return

	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") or ""
	if MARKER in prompt:
		return

	frappe.db.set_value("AI Agent Configuration", name, "system_prompt", prompt.rstrip() + ATTACHMENT_PROMPT)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
