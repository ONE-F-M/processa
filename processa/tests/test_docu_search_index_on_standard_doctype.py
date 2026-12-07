# Copyright (c) 2026, one-fm and contributors
"""Docu indexes a field on a standard or Single DocType through a Property Setter.

Customize Form has no search_index property in Frappe v15, so the change used to be dropped
and the apply reported "unchanged".
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_doctype

STANDARD = "ToDo"
STANDARD_FIELD = "allocated_to"
SINGLE = "System Settings"
SINGLE_FIELD = "language"
CUSTOM_DT = "Docu Search Index Probe"


def _field(doctype, fieldname, **extra):
	"""The IR row for a live field, so only the keys passed in ``extra`` can differ from it."""
	df = frappe.get_meta(doctype).get_field(fieldname)
	row = {"fieldname": fieldname, "label": df.label, "fieldtype": df.fieldtype}
	if df.options:
		row["options"] = df.options
	row.update(extra)
	return row


def _apply(doctype, *fields):
	return apply_doctype(frappe.as_json({"doctype_name": doctype, "fields": list(fields)}))


def _setter(doctype, fieldname):
	name = f"{doctype}-{fieldname}-search_index"
	return name, frappe.db.get_value("Property Setter", name, "value")


class TestSearchIndexOnStandardDocType(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self._clean()
		frappe.clear_cache(doctype=STANDARD)
		self.assertFalse(frappe.get_meta(STANDARD).get_field(STANDARD_FIELD).search_index)

	def tearDown(self):
		self._clean()
		frappe.clear_cache(doctype=STANDARD)
		frappe.db.updatedb(STANDARD)
		frappe.db.commit()

	@staticmethod
	def _clean():
		frappe.db.delete("Property Setter", {"doc_type": STANDARD, "field_name": STANDARD_FIELD, "property": "search_index"})

	def _indexed(self):
		return bool(frappe.db.get_column_index(f"tab{STANDARD}", STANDARD_FIELD, unique=False))

	def test_indexing_a_field_writes_a_property_setter_and_builds_the_index(self):
		modified = frappe.db.get_value("DocType", STANDARD, "modified")
		result = _apply(STANDARD, _field(STANDARD, STANDARD_FIELD, search_index=1))

		self.assertEqual(result["action"], "customized")
		self.assertEqual(_setter(STANDARD, STANDARD_FIELD), (f"{STANDARD}-{STANDARD_FIELD}-search_index", "1"))
		self.assertEqual(
			frappe.db.get_value("Property Setter", f"{STANDARD}-{STANDARD_FIELD}-search_index", "property_type"), "Check"
		)
		self.assertTrue(self._indexed())
		self.assertTrue(frappe.get_meta(STANDARD).get_field(STANDARD_FIELD).search_index)
		self.assertEqual(frappe.db.get_value("DocType", STANDARD, "modified"), modified)

	def test_setting_it_back_to_zero_updates_the_same_property_setter(self):
		_apply(STANDARD, _field(STANDARD, STANDARD_FIELD, search_index=1))
		result = _apply(STANDARD, _field(STANDARD, STANDARD_FIELD, search_index=0))

		self.assertEqual(result["action"], "customized")
		self.assertEqual(_setter(STANDARD, STANDARD_FIELD), (f"{STANDARD}-{STANDARD_FIELD}-search_index", "0"))
		self.assertEqual(
			frappe.db.count("Property Setter", {"doc_type": STANDARD, "field_name": STANDARD_FIELD, "property": "search_index"}), 1
		)
		self.assertFalse(self._indexed())

	def test_an_ir_with_no_search_index_difference_is_unchanged(self):
		result = _apply(STANDARD, _field(STANDARD, STANDARD_FIELD, search_index=0))

		self.assertEqual(result["action"], "unchanged")
		self.assertIsNone(_setter(STANDARD, STANDARD_FIELD)[1])
		self.assertFalse(
			frappe.db.exists("Property Setter", {"doc_type": STANDARD, "field_name": STANDARD_FIELD, "property": "search_index"})
		)


class TestSearchIndexOnSingleDocType(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self._clean()
		frappe.clear_cache(doctype=SINGLE)
		self.assertFalse(frappe.get_meta(SINGLE).get_field(SINGLE_FIELD).search_index)

	def tearDown(self):
		self._clean()
		frappe.clear_cache(doctype=SINGLE)
		frappe.db.commit()

	@staticmethod
	def _clean():
		frappe.db.delete("Property Setter", {"doc_type": SINGLE, "field_name": SINGLE_FIELD, "property": "search_index"})

	def test_indexing_a_single_doctype_field_writes_a_property_setter(self):
		modified = frappe.db.get_value("DocType", SINGLE, "modified")
		result = _apply(SINGLE, _field(SINGLE, SINGLE_FIELD, search_index=1))

		self.assertEqual(result["action"], "customized")
		self.assertEqual(_setter(SINGLE, SINGLE_FIELD), (f"{SINGLE}-{SINGLE_FIELD}-search_index", "1"))
		self.assertEqual(frappe.db.get_value("DocType", SINGLE, "modified"), modified)

	def test_a_single_doctype_ir_with_no_difference_is_unchanged(self):
		result = _apply(SINGLE, _field(SINGLE, SINGLE_FIELD, search_index=0))

		self.assertEqual(result["action"], "unchanged")
		self.assertFalse(
			frappe.db.exists("Property Setter", {"doc_type": SINGLE, "field_name": SINGLE_FIELD, "property": "search_index"})
		)


class TestCustomDocTypeKeepsItsOwnSearchIndex(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": CUSTOM_DT,
				"module": "Processa Engine",
				"custom": 1,
				"fields": [{"fieldname": "cover_by", "fieldtype": "Data", "label": "Cover By"}],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1}],
			}
		).insert(ignore_permissions=True)  # perms: test fixture

	def tearDown(self):
		# Creating the DocType's table committed it, so the class rollback cannot remove it.
		frappe.delete_doc("DocType", CUSTOM_DT, force=True, ignore_permissions=True)  # perms: test fixture
		frappe.db.commit()

	def test_search_index_is_saved_on_the_doctypes_own_field(self):
		_apply(CUSTOM_DT, _field(CUSTOM_DT, "cover_by", search_index=1))

		self.assertEqual(frappe.db.get_value("DocField", {"parent": CUSTOM_DT, "fieldname": "cover_by"}, "search_index"), 1)
		self.assertFalse(frappe.db.exists("Property Setter", {"doc_type": CUSTOM_DT}))
