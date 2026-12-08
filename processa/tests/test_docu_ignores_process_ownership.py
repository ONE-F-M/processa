# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu changes a DocType for any user the roles admit, whoever owns the processes that list it."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_doctype
from processa.patches.v1_0.remove_doctype_change_request import DOCTYPES, execute


class TestDocuIgnoresProcessOwnership(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.tag = frappe.generate_hash(length=6)
		self.doctype = "Zz Own Probe " + self.tag.upper()
		self.owner = self._user("owner", "System Manager")
		self.editor = self._user("editor", "System Manager")
		self.outsider = self._user("outsider")
		apply_doctype(self._ir(), confirm=1)
		self.process = f"Zz Own Process {self.tag}"
		frappe.get_doc({
			"doctype": "Process", "process_name": self.process, "description": "ownership test",
			"process_owner": self.owner, "process_doctypes": [{"document_type": self.doctype}],
		}).insert(ignore_permissions=True)  # test fixture

	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("Process", self.process):
			frappe.delete_doc("Process", self.process, force=True, ignore_permissions=True)  # test cleanup
		if frappe.db.exists("DocType", self.doctype):
			frappe.delete_doc("DocType", self.doctype, force=True, ignore_permissions=True)  # test cleanup
		for email in (self.owner, self.editor, self.outsider):
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True, ignore_permissions=True)  # test cleanup

	def _user(self, key, role=None):
		email = f"zz_own_{key}_{self.tag}@example.com"
		frappe.get_doc({
			"doctype": "User", "email": email, "first_name": f"Own {key}", "send_welcome_email": 0,
			"enabled": 1, "roles": [{"role": role}] if role else [],
		}).insert(ignore_permissions=True)  # test fixture
		return email

	def _ir(self, extra=False):
		fields = [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}]
		if extra:
			fields.append({"fieldname": "extra", "fieldtype": "Data", "label": "Extra"})
		return json.dumps(
			{"doctype_name": self.doctype, "app": "processa", "module": "Processa Engine", "fields": fields}
		)

	def _has_extra(self):
		return bool(frappe.db.exists("DocField", {"parent": self.doctype, "fieldname": "extra"}))

	def test_a_user_who_does_not_own_the_listing_process_applies_the_change(self):
		frappe.set_user(self.editor)
		out = apply_doctype(self._ir(extra=True), confirm=1)

		self.assertEqual(out["status"], "applied")
		self.assertTrue(self._has_extra())

	def test_a_user_without_the_roles_is_still_refused_and_nothing_changes(self):
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			apply_doctype(self._ir(extra=True), confirm=1)

		frappe.set_user("Administrator")
		self.assertFalse(self._has_extra())

	def test_the_owner_only_view_of_doctypes_is_gone(self):
		frappe.set_user(self.editor)

		self.assertIn(self.doctype, frappe.get_list("DocType", filters={"name": self.doctype}, pluck="name"))
		self.assertTrue(frappe.has_permission("DocType", "write", doc=self.doctype))


class TestRemoveDoctypeChangeRequest(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for doctype in DOCTYPES:
			if frappe.db.exists("DocType", doctype):
				continue
			frappe.get_doc({
				"doctype": "DocType", "name": doctype, "module": "Processa Engine", "custom": 1,
				"istable": int(doctype.endswith("Approver")),
				"fields": [{"fieldname": "note", "fieldtype": "Data", "label": "Note"}],
				"permissions": [{"role": "System Manager", "read": 1}],
			}).insert(ignore_permissions=True)  # test fixture
		frappe.get_doc({"doctype": "Doctype Change Request", "note": "left over"}).insert(ignore_permissions=True)  # test fixture

	def tearDown(self):
		for doctype in DOCTYPES:
			if frappe.db.exists("DocType", doctype):
				frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)  # test cleanup

	def test_the_patch_removes_both_doctypes_with_their_records_and_can_run_again(self):
		execute()

		for doctype in DOCTYPES:
			self.assertFalse(frappe.db.exists("DocType", doctype))
			self.assertFalse(frappe.db.table_exists(doctype))
		execute()
