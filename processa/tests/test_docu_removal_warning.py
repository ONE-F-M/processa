# Copyright (c) 2026, one-fm and contributors
"""Docu shows one removal warning per preview, however many fields are removed (WI-005166)."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_doctype, preview_doctype

PARENT = "Docu Removal Warning Probe"
CHILD = f"{PARENT} Rows Item"
MISSING = "Docu Removal Warning Missing Probe"
NEW_TEXT = "Warning: The removal of an existing field will delete all its stored data"
OLD_FRAGMENT = "will delete its stored data."

TITLE = {"fieldname": "title", "fieldtype": "Data", "label": "Title"}
NOTE = {"fieldname": "note", "fieldtype": "Data", "label": "Note"}
AMOUNT = {"fieldname": "amount", "fieldtype": "Data", "label": "Amount"}


def _data(n):
	return {"fieldname": f"extra_{n}", "fieldtype": "Data", "label": f"Extra {n}"}


def _ir(fields, name=PARENT):
	return json.dumps(
		{"doctype_name": name, "app": "processa", "module": "Processa Engine", "fields": fields}
	)


def _table(columns):
	return {"fieldname": "rows", "fieldtype": "Table", "label": "Rows", "options": CHILD, "child_fields": columns}


class TestRemovalWarning(FrappeTestCase):
	def setUp(self):
		self.original = [TITLE, _data(1), _data(2), _data(3)]
		apply_doctype(_ir(self.original), confirm=1)

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in (PARENT, CHILD):
			frappe.delete_doc("DocType", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _count(self, out):
		return [w for w in out["warnings"] if w == NEW_TEXT]

	def test_dropping_several_fields_gives_one_line(self):
		out = preview_doctype(_ir([TITLE, _data(1)]))
		self.assertTrue(out["destructive"])
		self.assertEqual(sorted(out["diff"]["removed"]), ["Extra 2", "Extra 3"])
		self.assertEqual(out["summary"].count("2 removed"), 1)
		self.assertEqual(len(self._count(out)), 1)
		self.assertFalse([w for w in out["warnings"] if OLD_FRAGMENT in w])

	def test_dropping_fifty_one_fields_still_gives_one_line(self):
		many = [TITLE] + [_data(i) for i in range(1, 52)]
		apply_doctype(_ir(many), confirm=1)
		out = preview_doctype(_ir([TITLE]))
		self.assertTrue(out["destructive"])
		self.assertEqual(len(out["diff"]["removed"]), 51)
		self.assertEqual(len(self._count(out)), 1)
		self.assertFalse([w for w in out["warnings"] if OLD_FRAGMENT in w])

	def test_only_adding_a_field_has_no_removal_line(self):
		out = preview_doctype(_ir([*self.original, _data(4)]))
		self.assertFalse(out["destructive"])
		self.assertEqual(self._count(out), [])

	def test_dropping_a_child_column_gives_the_line_once_with_the_child_change(self):
		apply_doctype(_ir([TITLE, _table([NOTE, AMOUNT])]), confirm=1)
		out = preview_doctype(_ir([TITLE, _table([NOTE])]))
		self.assertTrue(out["destructive"])
		self.assertEqual(len(self._count(out)), 1)
		self.assertEqual(out["child_changes"][0]["table"], CHILD)
		self.assertTrue(out["child_changes"][0]["lines"])

	def test_removals_in_main_and_child_table_give_one_line(self):
		apply_doctype(_ir([TITLE, _data(1), _table([NOTE, AMOUNT])]), confirm=1)
		out = preview_doctype(_ir([TITLE, _table([NOTE])]))
		self.assertEqual(out["diff"]["removed"], ["Extra 1"])
		self.assertEqual(len(self._count(out)), 1)

	def test_previewing_a_new_doctype_has_no_removal_line(self):
		out = preview_doctype(_ir([TITLE], name=MISSING))
		self.assertEqual(out["action"], "create")
		self.assertNotIn(NEW_TEXT, out["warnings"])

	def test_a_destructive_change_still_needs_confirmation(self):
		with self.assertRaises(frappe.ValidationError):
			apply_doctype(_ir([TITLE]), confirm=0)
		self.assertTrue(frappe.get_meta(PARENT, cached=False).get_field("extra_1"))
		apply_doctype(_ir([TITLE]), confirm=1)
		self.assertFalse(frappe.get_meta(PARENT, cached=False).get_field("extra_1"))
