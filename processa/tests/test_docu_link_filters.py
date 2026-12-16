# Copyright (c) 2026, one-fm and contributors
"""Docu saves, reads and validates link_filters on a Link field through its API script.

The script is called the way a browser reaches it, through Frappe's own dispatcher, as the patch installs it.
"""

import json
from pathlib import Path
from types import CodeType

import frappe
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase
from frappe.utils.safe_exec import FrappeTransformer
from RestrictedPython import compile_restricted

from processa.api.docu import apply_doctype, get_doctype_schema
from processa.patches.v1_0 import docu_link_filters_scripts as patch

TARGET, SOURCE = "Docu Filter Probe Target", "Docu Filter Probe Source"
ACTIVE = [[TARGET, "status", "=", "Active"]]
STANDARD_FIELD = "allocated_to"
USER_FILTER = [["User", "enabled", "=", 1]]


def call(**args):
	frappe.local.form_dict = frappe._dict(cmd="docu_link_filters", **args)
	frappe.local.response = frappe._dict(docs=[])
	return execute_cmd("docu_link_filters")


def change(doctype: str, fieldname: str, options: str, rows) -> dict:
	return {
		"doctype": doctype,
		"changes": json.dumps(
			[{"fieldname": fieldname, "options": options, "link_filters": json.dumps(rows) if rows else ""}]
		),
	}


def make_doctype(name: str, fields: list) -> None:
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "field:title",
			"fields": fields,
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
		}
	).insert()


def uses_name(code: CodeType, name: str) -> bool:
	"""True when the compiled code, or any function nested in it, refers to the name."""
	return name in code.co_names or any(
		uses_name(const, name) for const in code.co_consts if isinstance(const, CodeType)
	)


class TestDocuLinkFilters(FrappeTestCase):
	def test_the_script_has_no_augmented_assignment_the_sandbox_cannot_run(self):
		# The sandbox turns "x += 1" into a call to _inplacevar_, which Frappe does not provide.
		source = (Path(patch.__file__).parent / "data" / "docu_link_filters.py").read_text()
		code = compile_restricted(source, filename="<server_script>", mode="exec", policy=FrappeTransformer)
		self.assertFalse(uses_name(code, "_inplacevar_"))

	def setUp(self):
		frappe.set_user("Administrator")
		self.cleanup()
		patch.execute()
		make_doctype(
			TARGET,
			[
				{"fieldname": "title", "fieldtype": "Data", "label": "Title", "unique": 1, "reqd": 1},
				{
					"fieldname": "status",
					"fieldtype": "Select",
					"label": "Status",
					"options": "Active\nClosed",
				},
			],
		)
		make_doctype(
			SOURCE,
			[
				{"fieldname": "title", "fieldtype": "Data", "label": "Title", "unique": 1, "reqd": 1},
				{"fieldname": "probe", "fieldtype": "Link", "label": "Probe", "options": TARGET},
			],
		)
		frappe.db.commit()
		self.addCleanup(self.cleanup)

	def cleanup(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Property Setter", {"doc_type": "ToDo", "property": "link_filters"})
		for name in (SOURCE, TARGET):
			if frappe.db.exists("DocType", name):
				frappe.delete_doc("DocType", name, force=True, ignore_permissions=True)  # test cleanup
			frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{name}`")
		frappe.clear_cache(doctype="ToDo")
		frappe.db.commit()

	def saved(self, doctype: str, fieldname: str) -> str:
		frappe.clear_cache(doctype=doctype)
		return frappe.get_meta(doctype).get_field(fieldname).link_filters or ""

	def test_valid_filters_are_saved_on_a_custom_form_and_read_back(self):
		call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		self.assertEqual(json.loads(self.saved(SOURCE, "probe")), ACTIVE)
		self.assertEqual(json.loads(call(doctype=SOURCE)["filters"]["probe"]), ACTIVE)

	def test_the_filters_are_applied_again_without_a_second_write(self):
		call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		before = frappe.db.get_value("DocType", SOURCE, "modified")
		call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		self.assertEqual(frappe.db.get_value("DocType", SOURCE, "modified"), before)
		self.assertEqual(json.loads(self.saved(SOURCE, "probe")), ACTIVE)

	def test_the_filters_survive_reading_the_form_back_and_applying_it_again(self):
		call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		ir = get_doctype_schema(SOURCE)["doctype_ir"]
		for field in ir["fields"]:
			if field["fieldtype"] == "Link":
				field["link_filters"] = call(doctype=SOURCE)["filters"][field["fieldname"]]
		apply_doctype(json.dumps(ir), confirm=1)
		call(
			doctype=SOURCE,
			changes=json.dumps(
				[
					{"fieldname": f["fieldname"], "options": f["options"], "link_filters": f["link_filters"]}
					for f in ir["fields"]
					if f["fieldtype"] == "Link"
				]
			),
			confirm=1,
		)
		self.assertEqual(json.loads(self.saved(SOURCE, "probe")), ACTIVE)

	def test_clearing_the_filters_removes_them(self):
		call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		call(**change(SOURCE, "probe", TARGET, None), confirm=1)
		self.assertEqual(self.saved(SOURCE, "probe"), "")
		self.assertEqual(call(doctype=SOURCE)["filters"], {})

	def test_a_standard_field_gets_a_property_setter_and_loses_it_when_cleared(self):
		call(**change("ToDo", STANDARD_FIELD, "User", USER_FILTER), confirm=1)
		self.assertEqual(json.loads(self.saved("ToDo", STANDARD_FIELD)), USER_FILTER)
		setter = frappe.db.get_value(
			"Property Setter",
			{"doc_type": "ToDo", "field_name": STANDARD_FIELD, "property": "link_filters"},
			"property_type",
		)
		self.assertEqual(setter, "JSON")
		call(**change("ToDo", STANDARD_FIELD, "User", None), confirm=1)
		self.assertEqual(self.saved("ToDo", STANDARD_FIELD), "")
		self.assertFalse(
			frappe.db.exists("Property Setter", {"doc_type": "ToDo", "property": "link_filters"})
		)

	def test_a_filter_on_a_field_the_target_lacks_is_refused_and_nothing_is_saved(self):
		for confirm in (0, 1):
			with self.assertRaises(frappe.ValidationError) as refused:
				call(
					**change(SOURCE, "probe", TARGET, [[TARGET, "no_such_field", "=", "x"]]), confirm=confirm
				)
			self.assertIn("no_such_field", str(refused.exception))
		self.assertEqual(self.saved(SOURCE, "probe"), "")

	def test_a_bad_operator_a_wrong_doctype_and_a_cross_field_value_are_refused(self):
		for row in (
			[TARGET, "status", "equals", "Active"],
			["User", "status", "=", "Active"],
			[TARGET, "status", "=", "eval:doc.title"],
			[TARGET, "status"],
		):
			with self.assertRaises(frappe.ValidationError):
				call(**change(SOURCE, "probe", TARGET, [row]), confirm=1)
		self.assertEqual(self.saved(SOURCE, "probe"), "")

	def test_text_that_is_not_a_list_of_filters_is_refused(self):
		for text in ("{nope", '{"a": 1}'):
			args = {
				"doctype": SOURCE,
				"changes": json.dumps([{"fieldname": "probe", "options": TARGET, "link_filters": text}]),
			}
			with self.assertRaises(frappe.ValidationError):
				call(**args, confirm=1)

	def test_someone_who_may_not_change_forms_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			call(doctype=SOURCE)
		with self.assertRaises(frappe.PermissionError):
			call(**change(SOURCE, "probe", TARGET, ACTIVE), confirm=1)
		frappe.set_user("Administrator")
		self.assertEqual(self.saved(SOURCE, "probe"), "")

	def test_a_second_patch_run_changes_nothing(self):
		before = frappe.db.get_value("Server Script", "Docu: Link Filters", "modified")
		patch.execute()
		self.assertEqual(frappe.db.get_value("Server Script", "Docu: Link Filters", "modified"), before)
