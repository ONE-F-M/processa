# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu deletes a custom DocType: preview, guards, child clean-up and the role gate."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_doctype, delete_doctype, preview_delete

DT = "Docu Delete Probe"
CHILD = "Docu Delete Probe Lines Item"
LINKER = "Docu Delete Probe Linker"
PROBE_USER = "docu.delete.probe@example.com"


class TestDocuDeleteDoctype(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(self._clean)
		self._clean()

	def _clean(self):
		frappe.set_user("Administrator")
		for name in (LINKER, DT, CHILD):
			if frappe.db.exists("DocType", name):
				frappe.delete_doc("DocType", name, force=True)
		if frappe.db.exists("User", PROBE_USER):
			frappe.delete_doc("User", PROBE_USER, force=True)
		frappe.db.commit()

	def _make_parent(self):
		ir = {
			"doctype_name": DT,
			"app": "processa",
			"module": "Processa Engine",
			"fields": [
				{"fieldname": "subject", "fieldtype": "Data", "label": "Subject"},
				{
					"fieldname": "lines",
					"fieldtype": "Table",
					"label": "Lines",
					"child_fields": [{"fieldname": "note", "fieldtype": "Data", "label": "Note"}],
				},
			],
		}
		apply_doctype(json.dumps(ir), confirm=1)
		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))

	def _make_linker(self):
		ir = {
			"doctype_name": LINKER,
			"app": "processa",
			"module": "Processa Engine",
			"fields": [{"fieldname": "target", "fieldtype": "Link", "label": "Target", "options": DT}],
		}
		apply_doctype(json.dumps(ir), confirm=1)

	def test_deleting_an_unlinked_custom_doctype_removes_it_and_its_child(self):
		self._make_parent()

		preview = preview_delete(DT)
		self.assertTrue(preview["deletable"])
		self.assertEqual([c["name"] for c in preview["child_doctypes"]], [CHILD])
		self.assertEqual(preview["record_count"], 0)

		result = delete_doctype(DT, confirm=1)

		self.assertEqual(result["status"], "deleted")
		self.assertEqual(result["deleted_child_doctypes"], [CHILD])
		self.assertFalse(frappe.db.exists("DocType", DT))
		self.assertFalse(frappe.db.exists("DocType", CHILD))

	def test_deleting_without_confirmation_is_refused(self):
		self._make_parent()

		with self.assertRaises(frappe.ValidationError):
			delete_doctype(DT, confirm=0)

		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))

	def test_a_linked_doctype_is_refused_and_every_reference_is_named(self):
		self._make_parent()
		self._make_linker()

		preview = preview_delete(DT)
		self.assertFalse(preview["deletable"])
		self.assertEqual([r["doctype"] for r in preview["link_fields"]], [LINKER])

		process_ref = {"type": "Process", "name": "Probe Process Map", "via": "Process Doctype"}
		with patch("processa.api.docu._process_references", return_value=[process_ref]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				delete_doctype(DT, confirm=1)

		message = str(ctx.exception)
		self.assertIn(LINKER, message)
		self.assertIn("Probe Process Map", message)
		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))

	def test_a_process_map_reference_alone_blocks_deletion(self):
		self._make_parent()
		process_ref = {"type": "BPMN Process Model", "name": "Probe Model", "via": "BPMN Process DocType"}

		with patch("processa.api.docu._process_references", return_value=[process_ref]):
			self.assertFalse(preview_delete(DT)["deletable"])
			with self.assertRaises(frappe.ValidationError) as ctx:
				delete_doctype(DT, confirm=1)

		self.assertIn("Probe Model", str(ctx.exception))
		self.assertTrue(frappe.db.exists("DocType", DT))

	def test_a_standard_doctype_is_refused(self):
		self.assertFalse(preview_delete("ToDo")["deletable"])

		with self.assertRaises(frappe.ValidationError):
			delete_doctype("ToDo", confirm=1)

		self.assertTrue(frappe.db.exists("DocType", "ToDo"))

	def test_a_user_without_the_role_cannot_delete(self):
		self._make_parent()
		frappe.get_doc(
			{"doctype": "User", "email": PROBE_USER, "first_name": "Docu Delete", "send_welcome_email": 0}
		).insert()
		frappe.set_user(PROBE_USER)

		with patch("processa.api.a2a.allowed_roles_for", return_value=set()):
			with self.assertRaises(frappe.PermissionError):
				preview_delete(DT)
			with self.assertRaises(frappe.PermissionError):
				delete_doctype(DT, confirm=1)

		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))
