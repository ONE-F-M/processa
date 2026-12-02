# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu builds forms with Autocomplete, Barcode, Button, Geolocation, HTML Editor, Icon, Image and JSON fields."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.docu.validators import ALLOWED_FIELDTYPES, validate_doctype_ir
from processa.api.docu import _docu_user, apply_doctype, get_doctype_schema

NEW_TYPES = ("Autocomplete", "Barcode", "Button", "Geolocation", "HTML Editor", "Icon", "Image", "JSON")
DOCTYPE = "Docu Field Types Probe"


def _field(fieldtype: str, **extra) -> dict:
	name = fieldtype.lower().replace(" ", "_")
	return {"fieldname": f"probe_{name}", "label": f"Probe {fieldtype}", "fieldtype": fieldtype, **extra}


def _all_types_ir() -> dict:
	fields = [
		_field("Attach Image"),
		_field("Autocomplete", options="Red\nGreen"),
		_field("Barcode"),
		_field("Button"),
		_field("Geolocation"),
		_field("HTML Editor"),
		_field("Icon"),
		_field("Image", options="probe_attach_image"),
		_field("JSON"),
	]
	app = frappe.db.get_value("Module Def", "Processa Engine", "app_name")
	return {"doctype_name": DOCTYPE, "app": app, "module": "Processa Engine", "fields": fields}


def _violations(*fields, doctype_name: str = "Docu Field Types Rules") -> list:
	return validate_doctype_ir({"doctype_name": doctype_name, "fields": list(fields)})["violations"]


class TestDocuFieldTypeRules(FrappeTestCase):
	def test_every_new_type_is_allowed(self):
		self.assertTrue(set(NEW_TYPES) <= ALLOWED_FIELDTYPES)

	def test_a_form_using_every_new_type_is_valid(self):
		verdict = validate_doctype_ir(_all_types_ir())

		self.assertTrue(verdict["valid"], verdict["violations"])

	def test_autocomplete_without_options_is_refused(self):
		violations = _violations(_field("Autocomplete"))

		self.assertEqual(len(violations), 1)
		self.assertIn("'Autocomplete' field requires 'options'", violations[0])

	def test_image_without_options_is_refused(self):
		violations = _violations(_field("Attach Image"), _field("Image"))

		self.assertEqual(len(violations), 1)
		self.assertIn("'Image' field requires 'options'", violations[0])

	def test_image_naming_a_field_that_is_not_attach_image_is_refused(self):
		violations = _violations(_field("Attach"), _field("Image", options="probe_attach"))

		self.assertEqual(len(violations), 1)
		self.assertIn("'probe_attach' is not one", violations[0])

	def test_button_with_a_data_value_is_refused(self):
		violations = _violations(_field("Button", reqd=1, default="Go"))

		self.assertEqual(len(violations), 2)
		self.assertIn("'reqd' cannot be set", violations[0])
		self.assertIn("'default' cannot be set", violations[1])

	def test_types_without_a_rule_need_no_options(self):
		for fieldtype in ("Barcode", "Geolocation", "HTML Editor", "Icon", "JSON"):
			self.assertEqual(_violations(_field(fieldtype)), [], fieldtype)


class TestDocuFieldTypesRoundTrip(FrappeTestCase):
	"""Creating a DocType syncs its table, which commits, so the test removes it itself."""

	def tearDown(self):
		frappe.db.rollback()
		if frappe.db.exists("DocType", DOCTYPE):
			frappe.delete_doc("DocType", DOCTYPE, force=True)
			frappe.db.commit()

	def test_each_new_type_is_created_read_back_and_edited(self):
		apply_doctype(frappe.as_json(_all_types_ir()), confirm=1)

		frappe.clear_cache(doctype=DOCTYPE)
		meta = frappe.get_meta(DOCTYPE)
		for fieldtype in NEW_TYPES:
			self.assertEqual(meta.get_field(f"probe_{fieldtype.lower().replace(' ', '_')}").fieldtype, fieldtype)

		ir = get_doctype_schema(DOCTYPE)["doctype_ir"]
		for field in ir["fields"]:
			if field["fieldname"] == "probe_button":
				field["label"] = "Probe Button Renamed"
		apply_doctype(frappe.as_json(ir), confirm=1)

		frappe.clear_cache(doctype=DOCTYPE)
		self.assertEqual(frappe.get_meta(DOCTYPE).get_field("probe_button").label, "Probe Button Renamed")

	def test_the_doctype_loads_for_desk(self):
		from frappe.desk.form.load import getdoctype

		apply_doctype(frappe.as_json(_all_types_ir()), confirm=1)
		frappe.clear_cache(doctype=DOCTYPE)
		getdoctype(DOCTYPE)

		loaded = {df.fieldtype for df in frappe.response["docs"][0].fields}
		self.assertTrue(set(NEW_TYPES) <= loaded)


class TestFieldTypeChangeGuard(FrappeTestCase):
	"""Creating and deleting a Custom Field runs ALTER TABLE, which commits, so each test cleans up itself."""

	FIELDNAME = "docu_type_guard_probe"

	def setUp(self):
		self._drop_field()

	def tearDown(self):
		frappe.db.rollback()
		self._drop_field()

	def _drop_field(self):
		frappe.db.delete("ToDo", {"name": "docu-type-guard-row"})
		name = frappe.db.get_value("Custom Field", {"dt": "ToDo", "fieldname": self.FIELDNAME})
		if name:
			frappe.delete_doc("Custom Field", name)
			frappe.db.commit()
		frappe.clear_cache(doctype="ToDo")

	def _make_field(self, fieldtype: str, owner: str = "Administrator"):
		field = {"fieldname": self.FIELDNAME, "label": "Docu Type Guard", "fieldtype": fieldtype}
		create_custom_fields({"ToDo": [{**field, "insert_after": "description"}]})
		frappe.db.set_value("Custom Field", {"dt": "ToDo", "fieldname": self.FIELDNAME}, "owner", owner)
		frappe.db.commit()
		frappe.clear_cache(doctype="ToDo")

	def _change_to(self, fieldtype: str):
		field = {"fieldname": self.FIELDNAME, "label": "Docu Type Guard", "fieldtype": fieldtype}
		apply_doctype(frappe.as_json({"doctype_name": "ToDo", "fields": [field]}), confirm=1)
		frappe.clear_cache(doctype="ToDo")
		return frappe.get_meta("ToDo").get_field(self.FIELDNAME).fieldtype

	def test_types_frappe_allows_changing_between_still_change(self):
		for current, wanted in (("Data", "Barcode"), ("Code", "Geolocation"), ("Text", "HTML Editor")):
			self._drop_field()
			self._make_field(current)
			self.assertEqual(self._change_to(wanted), wanted)

	def test_a_type_frappe_refuses_is_refused_when_the_field_holds_data(self):
		self._make_field("Data")
		now = frappe.utils.now()
		frappe.db.bulk_insert(
			"ToDo",
			["name", "creation", "modified", "owner", "modified_by", "description", self.FIELDNAME],
			[["docu-type-guard-row", now, now, "Administrator", "Administrator", "Docu type guard", "kept"]],
		)

		with self.assertRaises(frappe.ValidationError) as refused:
			self._change_to("JSON")

		self.assertIn("is a Data field and cannot become JSON", str(refused.exception))

	def test_an_empty_docu_field_is_recreated_as_a_type_frappe_refuses(self):
		self._make_field("Data", owner=_docu_user())

		self.assertEqual(self._change_to("Autocomplete"), "Autocomplete")
