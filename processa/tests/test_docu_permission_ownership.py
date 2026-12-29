# Copyright (c) 2026, one-fm and contributors
"""Permission rules and seed rows stay inside the DocTypes Docu created."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import docu, docu_seed
from processa.install import doctype_has_permission


class TestDocuPermissionOwnership(FrappeTestCase):
	def test_rules_on_a_doctype_docu_did_not_create_are_refused(self):
		current = docu._read_doctype_ir("ToDo")
		ir = {**current, "permissions": [{"role": "Guest", "read": 1, "write": 1}]}
		before = frappe.db.count("Custom DocPerm", {"parent": "ToDo"})
		self.assertRaises(frappe.PermissionError, docu._apply_ir_now, ir, [])
		self.assertEqual(frappe.db.count("Custom DocPerm", {"parent": "ToDo"}), before)

	def test_seeding_a_doctype_docu_did_not_create_is_refused(self):
		ir = {"doctype_name": "Role", "fields": [], "seed_records": [{"role_name": "Zz Seeded"}]}
		self.assertRaises(frappe.PermissionError, docu_seed.seed_records, ir)

	def test_process_owner_changes_only_their_own_doctypes(self):
		email = f"zz_po_{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Po",
				"send_welcome_email": 0,
				"roles": [{"role": "Process Owner"}],
			}
		).insert(ignore_permissions=True)
		todo = frappe.get_doc("DocType", "ToDo")
		self.assertFalse(doctype_has_permission(todo, "write", email))
		self.assertIsNone(doctype_has_permission(todo, "read", email))
		todo.owner = email
		self.assertIsNone(doctype_has_permission(todo, "write", email))
