"""Add the Process Owner rules on AI Agent Configuration where Custom DocPerm replaces the DocType's own."""

import frappe

DOCTYPE = "AI Agent Configuration"
ROLE = "Process Owner"
RULES = ({"if_owner": 0, "read": 1}, {"if_owner": 1, "read": 0, "write": 1, "create": 1})


def execute():
	if not frappe.db.exists("Role", ROLE) or not frappe.db.exists("Custom DocPerm", {"parent": DOCTYPE}):
		return
	for rule in RULES:
		key = {"parent": DOCTYPE, "role": ROLE, "permlevel": 0, "if_owner": rule["if_owner"]}
		if frappe.db.exists("Custom DocPerm", key):
			continue
		frappe.get_doc({
			"doctype": "Custom DocPerm", "parenttype": "DocType", "parentfield": "permissions",
			"email": 0, "export": 0, "print": 0, "report": 0, "share": 0, **key, **rule,
		}).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=DOCTYPE)
