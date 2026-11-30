# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu reports a change as applied only when reading the DocType back shows it."""

from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import _unapplied_changes, apply_doctype

DOCTYPE = "ToDo"
FIELDNAME = "docu_confirm_choice"


def _field(options: str = "Red\nBlue") -> dict:
	return {"fieldname": FIELDNAME, "label": "Docu Confirm Choice", "fieldtype": "Select", "options": options}


def _saved(*fields) -> dict:
	return {"doctype_name": DOCTYPE, "fields": list(fields)}


class TestUnappliedChanges(FrappeTestCase):
	def _check(self, saved: dict, requested_fields: list, skipped: list | None = None) -> list[str]:
		requested = {"doctype_name": DOCTYPE, "fields": requested_fields}
		with patch("processa.api.docu._read_doctype_ir", return_value=saved):
			return _unapplied_changes(DOCTYPE, requested, skipped or [])

	def test_a_field_missing_from_the_saved_doctype_is_reported(self):
		unapplied = self._check(_saved(), [_field()])

		self.assertEqual(unapplied, ["Field Docu Confirm Choice was not added."])

	def test_an_option_change_that_did_not_save_is_reported(self):
		unapplied = self._check(_saved(_field("Red")), [_field("Red\nBlue")])

		self.assertEqual(len(unapplied), 1)
		self.assertIn("still has options Red", unapplied[0])

	def test_a_saved_change_reports_nothing(self):
		self.assertEqual(self._check(_saved(_field()), [_field()]), [])

	def test_a_field_skipped_as_a_duplicate_label_is_not_reported(self):
		skipped = [{"label": "Docu Confirm Choice", "existing": "other_field"}]

		self.assertEqual(self._check(_saved(), [_field()], skipped), [])

	def test_a_table_field_pointing_at_its_new_child_is_not_reported(self):
		table = {"fieldname": "rows", "label": "Rows", "fieldtype": "Table", "options": ""}
		saved = {**table, "options": "Docu Confirm Rows"}

		self.assertEqual(self._check(_saved(saved), [table]), [])


class TestApplyDoctypeVerifies(FrappeTestCase):
	"""Creating and deleting a Custom Field runs ALTER TABLE, which commits, so each test cleans up itself."""

	def setUp(self):
		self._drop_field()

	def tearDown(self):
		frappe.db.rollback()
		self._drop_field()

	def _drop_field(self):
		name = frappe.db.get_value("Custom Field", {"dt": DOCTYPE, "fieldname": FIELDNAME})
		if name:
			frappe.delete_doc("Custom Field", name)
			frappe.db.commit()
		frappe.clear_cache(doctype=DOCTYPE)

	def test_an_applied_change_is_verified(self):
		result = apply_doctype(frappe.as_json({"doctype_name": DOCTYPE, "fields": [_field()]}), confirm=1)

		self.assertTrue(result["verified"])
		self.assertEqual(result["unapplied"], [])

	def test_a_change_that_does_not_take_effect_is_not_verified(self):
		create_custom_fields({DOCTYPE: [{**_field("Red"), "insert_after": "description"}]})
		frappe.clear_cache(doctype=DOCTYPE)
		with patch("processa.api.docu._customize_standard_doctype", return_value="updated"):
			result = apply_doctype(
				frappe.as_json({"doctype_name": DOCTYPE, "fields": [_field("Red\nBlue")]}), confirm=1
			)

		self.assertFalse(result["verified"])
		self.assertIn("options", result["unapplied"][0])
