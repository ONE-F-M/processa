"""The sample data tool reads Processa Settings Instance Type and runs only on Local, Staging and BA; General Chat relays the refusal as written."""

import frappe

from processa.patches.v1_0.add_lumina_sample_data_tool import AGENT_ID, upsert_tool_script

OLD_RULE = "- When the tool says sample data creation is not available on this site, tell the user the feature is only available on local and staging, and do nothing else."
NEW_RULE = (
	"- When the tool says sample data creation is only available on local and staging environments, "
	'reply with exactly "Sample data creation is only available on local and staging environments." '
	"and do nothing else."
)


def execute():
	upsert_tool_script()
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name:
		return

	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") or ""
	if OLD_RULE not in prompt:
		return

	frappe.db.set_value("AI Agent Configuration", name, "system_prompt", prompt.replace(OLD_RULE, NEW_RULE))
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
