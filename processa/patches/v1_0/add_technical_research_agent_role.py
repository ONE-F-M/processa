"""The Technical Research Agent role: read-only on the doctypes its map reads, and allowed on the perplexity_search connector."""

import frappe
from frappe.permissions import add_permission

ROLE = "Technical Research Agent"
DOCTYPES = (
	"Work Item",
	"Technical Research",
	"AI Agent Configuration",
	"BPMN Process Model",
	"BPMN Connector",
	"BPMN Connector Operation",
	"AI Skill",
)


def execute():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE}).insert(ignore_permissions=True)  # patch writes system configuration
	for doctype in DOCTYPES:
		add_permission(doctype, ROLE)
	if frappe.db.exists("BPMN Connector", "perplexity_search"):
		connector = frappe.get_doc("BPMN Connector", "perplexity_search")
		if ROLE not in [row.role for row in connector.allowed_roles]:
			connector.append("allowed_roles", {"role": ROLE})
			connector.save(ignore_permissions=True)  # patch writes system configuration
