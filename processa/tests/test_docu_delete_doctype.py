# Copyright (c) 2026, one-fm and contributors
"""Docu deletes a custom DocType through its two API scripts, and refuses what it must not delete.

The scripts are called the way a browser reaches them, through Frappe's own dispatcher, as the patch installs them.
"""

import frappe
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_delete_doctype_scripts as patch

DT = "Docu Delete Probe"
CHILD = "Docu Delete Probe Lines"
LINKER = "Docu Delete Probe Linker"
PROCESS = "Docu Delete Probe Process"
USER = "docu.delete.probe@example.com"
PERMS = [{"role": "System Manager", "read": 1, "write": 1, "create": 1}]


def call(cmd: str, **args):
	frappe.local.form_dict = frappe._dict(cmd=cmd, **args)
	frappe.local.response = frappe._dict(docs=[])
	return execute_cmd(cmd)


def make_doctype(name: str, fields: list, **extra) -> None:
	frappe.get_doc(
		{"doctype": "DocType", "name": name, "module": "Core", "custom": 1, "fields": fields, "permissions": PERMS, **extra}
	).insert()


class TestDocuDeleteDoctype(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.cleanup()
		patch.execute()
		make_doctype(CHILD, [{"fieldname": "note", "fieldtype": "Data", "label": "Note"}], istable=1)
		make_doctype(
			DT,
			[
				{"fieldname": "subject", "fieldtype": "Data", "label": "Subject"},
				{"fieldname": "lines", "fieldtype": "Table", "label": "Lines", "options": CHILD},
			],
		)
		frappe.db.commit()
		self.addCleanup(self.cleanup)

	def cleanup(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Process", {"name": PROCESS})
		frappe.db.delete("Process Doctype", {"parent": PROCESS})
		if frappe.db.exists("User", USER):
			frappe.delete_doc("User", USER, force=True, ignore_permissions=True)  # test cleanup
		for name in (LINKER, DT, CHILD):
			if frappe.db.exists("DocType", name):
				frappe.delete_doc("DocType", name, force=True, ignore_permissions=True)  # test cleanup
			frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{name}`")
		frappe.db.commit()

	def link_to_probe(self):
		make_doctype(LINKER, [{"fieldname": "target", "fieldtype": "Link", "label": "Target", "options": DT}])

	def test_deleting_an_unlinked_custom_doctype_removes_it_and_its_child(self):
		preview = call("docu_preview_delete", doctype=DT)
		self.assertTrue(preview["deletable"])
		self.assertEqual([c["name"] for c in preview["child_doctypes"]], [CHILD])

		result = call("docu_delete_doctype", doctype=DT, confirm=1)

		self.assertEqual(result["status"], "deleted")
		self.assertEqual(result["deleted_child_doctypes"], [CHILD])
		self.assertFalse(frappe.db.exists("DocType", DT))
		self.assertFalse(frappe.db.exists("DocType", CHILD))

	def test_deleting_without_confirmation_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			call("docu_delete_doctype", doctype=DT)
		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))

	def test_a_linked_doctype_or_a_process_map_blocks_it_and_every_reference_is_named(self):
		self.link_to_probe()
		frappe.get_doc(
			{
				"doctype": "Process",
				"process_name": PROCESS,
				"description": "probe",
				"process_owner": "Administrator",
				"process_doctypes": [{"document_type": DT}],
			}
		).insert()

		preview = call("docu_preview_delete", doctype=DT)
		self.assertFalse(preview["deletable"])
		self.assertEqual([r["doctype"] for r in preview["link_fields"]], [LINKER])
		self.assertEqual([r["name"] for r in preview["process_references"]], [PROCESS])

		with self.assertRaises(frappe.ValidationError) as ctx:
			call("docu_delete_doctype", doctype=DT, confirm=1)
		self.assertIn(LINKER, str(ctx.exception))
		self.assertIn(PROCESS, str(ctx.exception))
		self.assertTrue(frappe.db.exists("DocType", DT))
		self.assertTrue(frappe.db.exists("DocType", CHILD))

	def test_a_standard_doctype_is_refused(self):
		self.assertFalse(call("docu_preview_delete", doctype="ToDo")["deletable"])
		with self.assertRaises(frappe.ValidationError):
			call("docu_delete_doctype", doctype="ToDo", confirm=1)
		self.assertTrue(frappe.db.exists("DocType", "ToDo"))

	def test_a_user_without_the_role_cannot_delete(self):
		frappe.get_doc(
			{"doctype": "User", "email": USER, "first_name": "Docu Delete", "send_welcome_email": 0}
		).insert()
		frappe.set_user(USER)
		with self.assertRaises(frappe.PermissionError):
			call("docu_preview_delete", doctype=DT)
		with self.assertRaises(frappe.PermissionError):
			call("docu_delete_doctype", doctype=DT, confirm=1)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("DocType", DT))

	def test_a_second_patch_run_changes_nothing(self):
		before = frappe.db.get_value("Server Script", "Docu: Delete Doctype", "modified")
		patch.execute()
		self.assertEqual(frappe.db.get_value("Server Script", "Docu: Delete Doctype", "modified"), before)
