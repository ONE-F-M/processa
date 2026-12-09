"""General Chat can create sample documents: creates the tool script behind the create_sample_documents shape and adds the sample data rules to the prompt."""

from pathlib import Path

import frappe

AGENT_ID = "lumina_general_chat"
TOOL_SCRIPT = "Lumina - Tool Create Sample Documents"
MARKER = "create_sample_documents"
SCRIPT_FILE = Path(__file__).parent / "data" / "lumina_create_sample_documents.py"

SAMPLE_DATA_PROMPT = """

SAMPLE DATA:
- When the user asks for sample, test or dummy records (for example "create 5 RFMs, 5 POs, 5 purchase receipts and 10 partial purchase invoices"), work out the document types and quantities, reply with that plan and ask the user to confirm before creating anything.
- Use `get_doctype_schema` to find each type's mandatory fields. Fill every field you can with realistic dummy values, taking linked records from `get_list`, and ask only for what you cannot infer, such as a payment date.
- Create the documents with `create_sample_documents`, one document type per call, parents first (for example the purchase order before its receipt and invoice), passing the linked names. Set `submit` to true when a later document needs a submitted parent.
- When the user says "run automatically", ask no questions and need no confirmation: fill all mandatory fields with context-appropriate dummy values and finish the whole request in one turn.
- When the tool says sample data creation is not available on this site, tell the user the feature is only available on local and staging, and do nothing else.
- Finish by reporting how many documents of each type were created any errors the tool returned, and any `ignored_fields` (values you asked for that were not saved because the agent user cannot write them), naming each field, and any `direct_fallbacks` (documents saved by direct insert because a normal insert was permission-denied; they skip hooks and notifications)."""


def execute():
	upsert_tool_script()
	append_prompt()


def upsert_tool_script():
	script = SCRIPT_FILE.read_text()
	if not frappe.db.exists("Server Script", TOOL_SCRIPT):
		frappe.get_doc(
			{"doctype": "Server Script", "name": TOOL_SCRIPT, "script_type": "API", "allow_guest": 0, "disabled": 0, "script": script}
		).insert(ignore_permissions=True)  # patch: the Lumina tool script
	elif frappe.db.get_value("Server Script", TOOL_SCRIPT, "script") != script:
		frappe.db.set_value("Server Script", TOOL_SCRIPT, "script", script)


def append_prompt():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return

	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") or ""
	if MARKER in prompt:
		return

	frappe.db.set_value("AI Agent Configuration", name, "system_prompt", prompt.rstrip() + SAMPLE_DATA_PROMPT)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
