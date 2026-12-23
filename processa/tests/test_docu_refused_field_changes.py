# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu handles a field change Customize Form refuses instead of losing the whole save behind it."""

from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import _docu_user, apply_doctype, apply_field_properties
from processa.ai_agent_registry.definitions.docu.validators import validate_doctype_ir

DOCTYPE = "ToDo"
FIELDNAME = "docu_refused_change_date"


def _ir(*fields) -> str:
	return frappe.as_json({"doctype_name": DOCTYPE, "fields": list(fields)})


def _date_field(fieldtype: str = "Date") -> dict:
	return {"fieldname": FIELDNAME, "label": "Docu Refused Change Date", "fieldtype": fieldtype}


class TestRefusedTypeChange(FrappeTestCase):
	"""Creating and deleting a Custom Field runs ALTER TABLE, which commits, so each test cleans up itself."""

	def setUp(self):
		self._drop_field()
		create_custom_fields({DOCTYPE: [{**_date_field("Data"), "insert_after": "description"}]})
		frappe.db.set_value("Custom Field", {"dt": DOCTYPE, "fieldname": FIELDNAME}, "owner", _docu_user())
		frappe.db.commit()
		frappe.clear_cache(doctype=DOCTYPE)

	def tearDown(self):
		frappe.db.rollback()
		self._drop_field()

	def _drop_field(self):
		name = frappe.db.get_value("Custom Field", {"dt": DOCTYPE, "fieldname": FIELDNAME})
		if name:
			frappe.delete_doc("Custom Field", name)
			frappe.db.commit()
		frappe.clear_cache(doctype=DOCTYPE)

	def test_an_empty_docu_field_is_recreated_with_the_new_type(self):
		apply_doctype(_ir(_date_field("Date")), confirm=1)

		frappe.clear_cache(doctype=DOCTYPE)
		self.assertEqual(frappe.get_meta(DOCTYPE).get_field(FIELDNAME).fieldtype, "Date")

	def test_a_field_holding_data_is_refused_in_plain_words(self):
		todo = frappe.get_doc(
			{"doctype": DOCTYPE, "description": "Docu refused change", "allocated_to": "Administrator"}
		).insert()
		frappe.db.set_value(DOCTYPE, todo.name, FIELDNAME, "10 Oct")

		with self.assertRaises(frappe.ValidationError) as refused:
			apply_doctype(_ir(_date_field("Date")), confirm=1)

		message = str(refused.exception)
		self.assertIn("is a Data field and cannot become Date", message)
		self.assertIn("The nearest option is to add a new Date field", message)
		self.assertIn("Select", message)
		self.assertNotIn("Traceback", message)
		self.assertEqual(frappe.get_meta(DOCTYPE).get_field(FIELDNAME).fieldtype, "Data")


CUSTOM_DT = "Docu Unfit Value Probe"
TOOLS = "processa.ai_agent_registry.definitions.docu.tools"
DOCU = "processa.api.docu"
RESIDENCY = "company_residency"


def _custom_ir(fieldtype: str, options: str = "", default: str = "") -> str:
	field = {"fieldname": RESIDENCY, "label": "Company Residency", "fieldtype": fieldtype}
	if options:
		field["options"] = options
	if default:
		field["default"] = default
	title = {"fieldname": "title", "label": "Title", "fieldtype": "Data"}
	return frappe.as_json({"doctype_name": CUSTOM_DT, "fields": [title, field]})


class TestStoredValuesMustFitTheNewType(FrappeTestCase):
	"""A column change commits the DocType save, so a misfit must be refused before anything is written."""

	def tearDown(self):
		frappe.db.rollback()
		self._drop()

	@staticmethod
	def _drop():
		if frappe.db.exists("DocType", CUSTOM_DT):
			frappe.delete_doc("DocType", CUSTOM_DT, force=True)
			frappe.db.commit()
		# Deleting a custom DocType can leave its table, and so its rows, behind for the next test.
		frappe.db.sql_ddl("drop table if exists `tabDocu Unfit Value Probe`")
		frappe.clear_cache(doctype=CUSTOM_DT)

	@classmethod
	def _create(cls, fieldtype: str, options: str = ""):
		cls._drop()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": CUSTOM_DT,
				"module": "Processa Engine",
				"custom": 1,
				"fields": [
					{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
					{
						"fieldname": RESIDENCY,
						"fieldtype": fieldtype,
						"label": "Company Residency",
						"options": options,
					},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		frappe.db.commit()

	@staticmethod
	def _record(value) -> str:
		doc = frappe.get_doc({"doctype": CUSTOM_DT, "title": "Probe"})
		if value is not None:
			doc.set(RESIDENCY, value)
		doc.insert()
		frappe.db.commit()
		return doc.name

	@staticmethod
	def _fieldtype() -> str:
		return frappe.db.get_value("DocField", {"parent": CUSTOM_DT, "fieldname": RESIDENCY}, "fieldtype")

	def test_values_that_do_not_fit_a_check_are_refused_naming_the_records(self):
		self._create("Select", "No\nYes")
		no = self._record("No")
		yes = self._record("Yes")

		with self.assertRaises(frappe.ValidationError) as refused:
			apply_doctype(_custom_ir("Check"), confirm=1)

		message = str(refused.exception)
		self.assertEqual(frappe.local.message_log[-1].get("title"), "Field type cannot change")
		self.assertIn("Company Residency", message)
		self.assertIn("is a Select field and cannot become Check", message)
		self.assertIn("2 record(s)", message)
		self.assertIn(no, message)
		self.assertIn(yes, message)
		self.assertNotIn("Traceback", message)
		# Nothing was written: the definition and the stored words are as they were.
		self.assertEqual(self._fieldtype(), "Select")
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, no, RESIDENCY), "No")
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, yes, RESIDENCY), "Yes")

	def test_empty_zero_and_one_become_a_check(self):
		self._create("Data")
		zero = self._record("0")
		one = self._record("1")
		never_set = self._record(None)
		blank = self._record("0")
		frappe.db.set_value(CUSTOM_DT, blank, RESIDENCY, "", update_modified=False)
		frappe.db.commit()

		apply_doctype(_custom_ir("Check"), confirm=1)

		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertEqual(self._fieldtype(), "Check")
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, zero, RESIDENCY), 0)
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, one, RESIDENCY), 1)
		# A Check column cannot be empty, so the empty records take 0 before the column changes.
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, never_set, RESIDENCY), 0)
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, blank, RESIDENCY), 0)

	def test_empty_values_take_the_field_default_when_there_is_one(self):
		self._create("Data")
		never_set = self._record(None)
		blank = self._record("3")
		kept = self._record("4")
		frappe.db.set_value(CUSTOM_DT, blank, RESIDENCY, "", update_modified=False)
		frappe.db.commit()

		apply_doctype(_custom_ir("Int", default="7"), confirm=1)

		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertEqual(self._fieldtype(), "Int")
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, never_set, RESIDENCY), 7)
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, blank, RESIDENCY), 7)
		# A stored value that converts is not touched.
		self.assertEqual(frappe.db.get_value(CUSTOM_DT, kept, RESIDENCY), 4)

	def test_a_refused_change_does_not_fill_the_empty_records(self):
		self._create("Select", "No\nYes")
		self._record("Yes")
		never_set = self._record(None)

		with self.assertRaises(frappe.ValidationError):
			apply_doctype(_custom_ir("Check"), confirm=1)

		self.assertEqual(self._fieldtype(), "Select")
		self.assertIsNone(frappe.db.get_value(CUSTOM_DT, never_set, RESIDENCY))

	def test_blank_text_is_cleared_when_a_field_becomes_a_date(self):
		self._create("Data")
		dated = self._record("2026-01-31")
		blank = self._record("x")
		frappe.db.set_value(CUSTOM_DT, blank, RESIDENCY, "", update_modified=False)
		frappe.db.commit()

		apply_doctype(_custom_ir("Date"), confirm=1)

		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertEqual(self._fieldtype(), "Date")
		self.assertEqual(str(frappe.db.get_value(CUSTOM_DT, dated, RESIDENCY)), "2026-01-31")
		self.assertIsNone(frappe.db.get_value(CUSTOM_DT, blank, RESIDENCY))

	def test_a_change_between_text_types_is_not_checked(self):
		self._create("Data")
		self._record("No")

		apply_doctype(_custom_ir("Select", "No\nYes"), confirm=1)

		self.assertEqual(self._fieldtype(), "Select")

	def test_a_type_change_with_no_records_still_applies(self):
		self._create("Select", "No\nYes")

		apply_doctype(_custom_ir("Check"), confirm=1)

		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertEqual(self._fieldtype(), "Check")

	def _half_change(self) -> tuple:
		"""A Data field whose definition already says Currency while the column is still varchar."""
		self._create("Data")
		abc = self._record("abc")
		twelve = self._record("12")
		frappe.db.set_value("DocField", {"parent": CUSTOM_DT, "fieldname": RESIDENCY}, "fieldtype", "Currency")
		frappe.db.commit()
		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertTrue(frappe.db.get_column_type(CUSTOM_DT, RESIDENCY).lower().startswith("varchar"))
		return abc, twelve

	def test_a_half_changed_field_is_refused_in_plain_words(self):
		abc, twelve = self._half_change()

		with self.assertRaises(frappe.ValidationError) as refused:
			apply_doctype(_custom_ir("Currency"), confirm=1)

		message = str(refused.exception)
		self.assertIn("Company Residency", message)
		self.assertIn(RESIDENCY, message)
		self.assertIn("the change never finished", message)
		self.assertIn(abc, message)
		self.assertNotIn(twelve, message)
		self.assertNotIn("DataError", message)
		self.assertEqual(frappe.local.message_log[-1].get("title"), "Field type cannot change")
		self.assertTrue(frappe.db.get_column_type(CUSTOM_DT, RESIDENCY).lower().startswith("varchar"))

	def test_another_field_cannot_be_edited_while_a_field_is_half_changed(self):
		self._half_change()

		with self.assertRaises(frappe.ValidationError) as refused:
			apply_field_properties(CUSTOM_DT, [{"fieldname": "title", "property": "label", "value": "New Title"}])

		message = str(refused.exception)
		self.assertIn("the change never finished", message)
		self.assertNotIn("DataError", message)
		self.assertEqual(frappe.db.get_value("DocField", {"parent": CUSTOM_DT, "fieldname": "title"}, "label"), "Title")

	def test_a_half_changed_field_finishes_once_the_value_is_corrected(self):
		abc, _twelve = self._half_change()
		frappe.db.set_value(CUSTOM_DT, abc, RESIDENCY, "5")
		frappe.db.commit()

		apply_doctype(_custom_ir("Currency"), confirm=1)

		frappe.clear_cache(doctype=CUSTOM_DT)
		self.assertTrue(frappe.db.get_column_type(CUSTOM_DT, RESIDENCY).lower().startswith("decimal"))

	def test_a_normal_change_to_currency_is_still_refused_with_the_present_message(self):
		self._create("Data")
		self._record("abc")

		with self.assertRaises(frappe.ValidationError) as refused:
			apply_doctype(_custom_ir("Currency"), confirm=1)

		message = str(refused.exception)
		self.assertIn("is a Data field and cannot become Currency", message)
		self.assertNotIn("the change never finished", message)
		self.assertEqual(self._fieldtype(), "Data")

	def test_a_field_whose_column_already_agrees_is_not_checked(self):
		self._create("Currency")
		self._record("5")

		with patch(f"{TOOLS}._refuse_misfits") as refuse, patch(f"{TOOLS}._settle_empty_values") as settle:
			apply_doctype(_custom_ir("Currency"), confirm=1)

		refuse.assert_not_called()
		settle.assert_not_called()

	def test_text_types_are_not_checked_even_when_the_column_is_text(self):
		self._create("Data")
		self._record("No")

		with patch(f"{TOOLS}._refuse_misfits") as refuse:
			apply_doctype(_custom_ir("Select", "No\nYes"), confirm=1)

		refuse.assert_not_called()

	def test_a_database_refusal_is_reported_in_plain_words_and_logged(self):
		self._create("Data")
		raw = "(1265, \"Data truncated for column 'company_residency' at row 1\")"

		with patch(f"{DOCU}._reconcile_custom_doctype", side_effect=frappe.db.DataError(raw)):
			with self.assertRaises(frappe.ValidationError) as refused:
				apply_doctype(_custom_ir("Data"), confirm=1)

		message = str(refused.exception)
		self.assertIn("the database refused the change", message)
		self.assertIn("The details are in the Error Log", message)
		for raw_word in ("pymysql", "DataError", "Data truncated"):
			self.assertNotIn(raw_word, message)
		self.assertTrue(frappe.db.exists("Error Log", {"method": f"Docu apply_doctype failed ({CUSTOM_DT})"}))

	def test_text_that_is_not_a_number_is_reported_in_plain_words(self):
		self._create("Data")
		refusal = frappe.db.OperationalError(1292, "Truncated incorrect DECIMAL value: 'abc'")

		with patch(f"{DOCU}._reconcile_custom_doctype", side_effect=refusal):
			with self.assertRaises(frappe.ValidationError) as refused:
				apply_doctype(_custom_ir("Data"), confirm=1)

		message = str(refused.exception)
		self.assertIn("the database refused the change", message)
		for raw_word in ("pymysql", "OperationalError", "Truncated incorrect"):
			self.assertNotIn(raw_word, message)

	def test_another_operational_error_keeps_the_present_message(self):
		self._create("Data")
		timeout = frappe.db.OperationalError(1205, "Lock wait timeout exceeded")

		with patch(f"{DOCU}._reconcile_custom_doctype", side_effect=timeout):
			with self.assertRaises(frappe.ValidationError) as refused:
				apply_doctype(_custom_ir("Data"), confirm=1)

		self.assertIn("Lock wait timeout exceeded", str(refused.exception))

	def test_any_other_error_keeps_the_present_message(self):
		self._create("Data")

		with patch(f"{DOCU}._reconcile_custom_doctype", side_effect=ValueError("boom")):
			with self.assertRaises(frappe.ValidationError) as refused:
				apply_doctype(_custom_ir("Data"), confirm=1)

		self.assertEqual(str(refused.exception), "Could not apply the form: ValueError: boom")


class TestNoParallelField(FrappeTestCase):
	def tearDown(self):
		# A field created by mistake commits its ALTER TABLE, so it is removed explicitly.
		name = frappe.db.get_value("Custom Field", {"dt": DOCTYPE, "fieldname": "docu_second_description"})
		if name:
			frappe.delete_doc("Custom Field", name)
			frappe.db.commit()

	def test_a_new_field_with_an_existing_label_is_not_created(self):
		result = apply_doctype(
			_ir({"fieldname": "docu_second_description", "label": "Description", "fieldtype": "Data"}), confirm=1
		)

		self.assertFalse(frappe.db.exists("Custom Field", {"dt": DOCTYPE, "fieldname": "docu_second_description"}))
		self.assertEqual(len(result["notes"]), 1)
		self.assertIn("(description)", result["notes"][0])


class TestFetchFromIsChecked(FrappeTestCase):
	def _violations(self, fetch_from: str) -> list:
		field = {"fieldname": "assignee_name", "label": "Assignee Name", "fieldtype": "Data", "fetch_from": fetch_from}
		return validate_doctype_ir({"doctype_name": DOCTYPE, "fields": [field]})["violations"]

	def test_a_target_field_the_linked_doctype_lacks_is_rejected(self):
		violations = self._violations("allocated_to.relieving_date")

		self.assertEqual(len(violations), 1)
		self.assertIn("'Assignee Name'", violations[0])
		self.assertIn("User does not have", violations[0])

	def test_a_space_in_the_fetch_from_is_rejected(self):
		self.assertIn("no spaces", self._violations("allocated_to.full _name")[0])

	def test_a_real_target_field_passes(self):
		self.assertEqual(self._violations("allocated_to.full_name"), [])
