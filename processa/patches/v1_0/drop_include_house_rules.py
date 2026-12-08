# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""The Include House Rules check goes: the rules are part of each coding agent's system prompt."""

import frappe

FIELD = "include_house_rules"


def execute():
	if frappe.db.has_column("AI Agent Configuration", FIELD):
		frappe.db.sql_ddl(f"ALTER TABLE `tabAI Agent Configuration` DROP COLUMN `{FIELD}`")
	frappe.clear_cache(doctype="AI Agent Configuration")
