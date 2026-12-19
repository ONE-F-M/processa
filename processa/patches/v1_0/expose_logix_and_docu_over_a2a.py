"""Expose Logix and Docu Agent over A2A so ProsAlly can hand them a step; a site without them is unchanged."""

import frappe

AGENT_IDS = ("logix_agent", "docu_agent")


def execute():
	for agent_id in AGENT_IDS:
		name = frappe.db.get_value("AI Agent Configuration", {"agent_id": agent_id}, "name")
		if name:
			frappe.db.set_value("AI Agent Configuration", name, "a2a_exposed", 1)
