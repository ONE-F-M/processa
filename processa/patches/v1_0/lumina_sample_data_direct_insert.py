"""The sample data tool can insert directly, skipping workflow validation, and General Chat gets the rules for when to do so and room for the extra tool calls."""

import frappe
from frappe.utils import cint

from processa.patches.v1_0.add_lumina_sample_data_tool import AGENT_ID, upsert_tool_script

MARKER = "SAMPLE DATA - DIRECT INSERT"
MAX_TOOL_RECURSION = 15

DIRECT_INSERT_PROMPT = """

SAMPLE DATA - DIRECT INSERT:
- For document types with heavy workflow validations that are unrelated to what the user is testing (for example a leave application that needs a reliever, or medical insurance that needs an earlier step), call `create_sample_documents` with `direct` set to true and give every required field, plus the status fields (docstatus, workflow_state, status) in the state the user wants.
- A direct insert triggers no workflow, submission or hooks, so create the linked records yourself, parents first and one document type per call, and pass the returned names into the documents that link to them. For "10 preparation records each with linked work permits, PACI, residency and medical insurance", create those four linked types first, then the preparation records.
- Use the normal insert, not `direct`, when the user is testing the validation or the workflow itself.
- When the tool returns errors, missing fields or missing links, show the user the specific message, ask for the missing value, and retry only after you have it. Never report a document as created when it is in the errors list."""


def execute():
	upsert_tool_script()
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return

	config = frappe.get_doc("AI Agent Configuration", name)
	if MARKER not in (config.system_prompt or ""):
		frappe.db.set_value("AI Agent Configuration", name, "system_prompt", config.system_prompt.rstrip() + DIRECT_INSERT_PROMPT)
	constant_doctype = config.meta.get_field("constants").options
	for row in config.get("constants") or []:
		if row.constant_name == "max_tool_recursion" and cint(row.constant_value) < MAX_TOOL_RECURSION:
			frappe.db.set_value(constant_doctype, row.name, "constant_value", str(MAX_TOOL_RECURSION))
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
