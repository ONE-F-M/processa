# Copyright (c) 2026, one-fm and contributors
"""Docu saves, reads, validates and diffs Document Links through its API script and its library.

The script is called the way a browser reaches it, through Frappe's own dispatcher, as the patch installs it.
"""

import json
from pathlib import Path
from types import CodeType

import frappe
from frappe.desk.notifications import get_open_count
from frappe.handler import execute_cmd
from frappe.tests.utils import FrappeTestCase
from frappe.utils.safe_exec import FrappeTransformer
from RestrictedPython import compile_restricted

from processa.api.docu import apply_doctype, get_doctype_schema
from processa.patches.v1_0 import docu_document_links_scripts as patch

PARENT, CHILD, HOLDER, ROW = (
	"Docu Links Probe Parent",
	"Docu Links Probe Child",
	"Docu Links Probe Holder",
	"Docu Links Probe Row",
)
CONTRACTS = {"link_doctype": CHILD, "link_fieldname": "parent_probe", "group": "Contracts"}
THROUGH_TABLE = {
	"link_doctype": ROW,
	"link_fieldname": "parent_probe",
	"group": "Held",
	"parent_doctype": HOLDER,
	"table_fieldname": "rows",
}


def call(**args):
	frappe.local.form_dict = frappe._dict(cmd="docu_document_links", **args)
	frappe.local.response = frappe._dict(docs=[])
	return execute_cmd("docu_document_links")


def change(doctype: str, rows: list, confirm: int = 1) -> dict:
	return {"doctype": doctype, "links": json.dumps(rows), "confirm": confirm}


def make_doctype(name: str, fields: list, **extra) -> None:
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"autoname": "hash" if extra.get("istable") else "field:title",
			"fields": fields,
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			**extra,
		}
	).insert()


def title_field() -> dict:
	return {"fieldname": "title", "fieldtype": "Data", "label": "Title", "unique": 1, "reqd": 1}


def link_field(fieldname: str, options: str) -> dict:
	return {"fieldname": fieldname, "fieldtype": "Link", "label": fieldname, "options": options}


def uses_name(code: CodeType, name: str) -> bool:
	"""True when the compiled code, or any function nested in it, refers to the name."""
	return name in code.co_names or any(
		uses_name(const, name) for const in code.co_consts if isinstance(const, CodeType)
	)


class TestDocuDocumentLinks(FrappeTestCase):
	def test_the_script_has_no_augmented_assignment_the_sandbox_cannot_run(self):
		# The sandbox turns "x += 1" into a call to _inplacevar_, which Frappe does not provide.
		source = (Path(patch.__file__).parent / "data" / "docu_document_links.py").read_text()
		code = compile_restricted(source, filename="<server_script>", mode="exec", policy=FrappeTransformer)
		self.assertFalse(uses_name(code, "_inplacevar_"))

	def setUp(self):
		frappe.set_user("Administrator")
		self.cleanup()
		patch.execute()
		make_doctype(PARENT, [title_field()])
		make_doctype(
			CHILD,
			[title_field(), link_field("parent_probe", PARENT), link_field("todo_probe", "ToDo")],
		)
		make_doctype(ROW, [link_field("parent_probe", PARENT)], istable=1)
		make_doctype(
			HOLDER,
			[title_field(), {"fieldname": "rows", "fieldtype": "Table", "label": "Rows", "options": ROW}],
		)
		frappe.db.commit()
		self.addCleanup(self.cleanup)

	def cleanup(self):
		frappe.set_user("Administrator")
		frappe.db.delete("DocType Link", {"parent": "ToDo", "custom": 1})
		frappe.db.delete("Property Setter", {"doc_type": "ToDo", "property": "links_order"})
		for name in (HOLDER, CHILD, ROW, PARENT):
			if frappe.db.exists("DocType", name):
				frappe.delete_doc("DocType", name, force=True, ignore_permissions=True)  # test cleanup
			frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{name}`")
		frappe.clear_cache(doctype="ToDo")
		frappe.db.commit()

	def saved(self, doctype: str) -> list:
		frappe.clear_cache(doctype=doctype)
		return [
			(row.link_doctype, row.link_fieldname, row.group or "") for row in frappe.get_meta(doctype).links
		]

	def test_links_are_saved_on_a_custom_form_and_the_panel_counts_them(self):
		call(**change(PARENT, [CONTRACTS]))
		self.assertEqual(self.saved(PARENT), [(CHILD, "parent_probe", "Contracts")])
		parent = frappe.get_doc({"doctype": PARENT, "title": "P1"}).insert()
		for title in ("C1", "C2"):
			frappe.get_doc({"doctype": CHILD, "title": title, "parent_probe": parent.name}).insert()
		frappe.clear_cache(doctype=PARENT)
		found = get_open_count(PARENT, parent.name)["count"]["external_links_found"]
		self.assertEqual([(d["doctype"], d["count"]) for d in found], [(CHILD, 2)])

	def test_a_link_through_a_child_table_is_saved_with_its_table_fieldname(self):
		call(**change(PARENT, [THROUGH_TABLE]))
		row = frappe.get_meta(PARENT, cached=False).links[0]
		self.assertEqual((row.parent_doctype, row.table_fieldname, row.is_child_table), (HOLDER, "rows", 1))

	def test_a_standard_form_gets_its_links_through_customize_form_and_skips_the_ones_it_has(self):
		before = frappe.db.count("DocType Link", {"parent": "ToDo"})
		wanted = {"link_doctype": CHILD, "link_fieldname": "todo_probe", "group": "Probes"}
		call(**change("ToDo", [wanted]))
		self.assertEqual(frappe.db.count("DocType Link", {"parent": "ToDo"}), before + 1)
		custom = frappe.db.get_value("DocType Link", {"parent": "ToDo", "link_doctype": CHILD}, "custom")
		self.assertEqual(custom, 1)
		call(**change("ToDo", [wanted]))
		self.assertEqual(frappe.db.count("DocType Link", {"parent": "ToDo"}), before + 1)
		self.assertIn((CHILD, "todo_probe", "Probes"), self.saved("ToDo"))

	def test_a_link_to_a_missing_doctype_is_refused_and_nothing_is_saved(self):
		for confirm in (0, 1):
			with self.assertRaises(frappe.ValidationError) as refused:
				call(**change(PARENT, [{"link_doctype": "No Such DocType", "link_fieldname": "x"}], confirm))
			self.assertIn("No Such DocType", str(refused.exception))
		self.assertEqual(self.saved(PARENT), [])

	def test_a_field_that_does_not_point_back_is_refused_and_nothing_is_saved(self):
		for row in (
			{"link_doctype": CHILD, "link_fieldname": "title"},
			{"link_doctype": CHILD, "link_fieldname": "todo_probe"},
			{"link_doctype": CHILD, "link_fieldname": "no_such_field"},
			{**THROUGH_TABLE, "table_fieldname": "no_such_table"},
			{**THROUGH_TABLE, "parent_doctype": ""},
		):
			with self.assertRaises(frappe.ValidationError):
				call(**change(PARENT, [row]))
		self.assertEqual(self.saved(PARENT), [])

	def test_a_connection_listed_twice_or_text_that_is_not_a_list_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			call(**change(PARENT, [CONTRACTS, CONTRACTS]))
		with self.assertRaises(frappe.ValidationError):
			call(doctype=PARENT, links=json.dumps({"link_doctype": CHILD}), confirm=1)
		self.assertEqual(self.saved(PARENT), [])

	def test_someone_who_may_not_change_forms_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			call(doctype=PARENT)
		with self.assertRaises(frappe.PermissionError):
			call(**change(PARENT, [CONTRACTS]))
		frappe.set_user("Administrator")
		self.assertEqual(self.saved(PARENT), [])

	def test_the_preview_says_what_would_change_without_changing_it(self):
		preview = call(**change(PARENT, [CONTRACTS], confirm=0))["preview"]
		self.assertEqual(preview, ["Connections: 1 new, 0 already there."])
		self.assertEqual(self.saved(PARENT), [])

	def test_reading_the_form_and_applying_it_again_changes_nothing(self):
		call(**change(PARENT, [CONTRACTS, THROUGH_TABLE]))
		read_back = call(doctype=PARENT)["links"]
		self.assertEqual(len(read_back), 2)
		before = frappe.db.get_value("DocType", PARENT, "modified")
		again = call(**change(PARENT, read_back))
		self.assertEqual(again["preview"], ["Connections: 0 new, 2 already there."])
		self.assertEqual(frappe.db.get_value("DocType", PARENT, "modified"), before)
		self.assertEqual(call(doctype=PARENT)["links"], read_back)

	def test_applying_the_form_again_through_docu_keeps_the_links(self):
		call(**change(PARENT, [CONTRACTS]))
		ir = get_doctype_schema(PARENT)["doctype_ir"]
		apply_doctype(json.dumps(ir), confirm=1)
		self.assertEqual(self.saved(PARENT), [(CHILD, "parent_probe", "Contracts")])

	def test_the_preview_counts_new_kept_and_removed_connections(self):
		call(**change(PARENT, [CONTRACTS]))
		preview = call(**change(PARENT, [THROUGH_TABLE], confirm=0))["preview"]
		self.assertEqual(preview, ["Connections: 1 new, 0 already there, 1 removed."])
		self.assertEqual(self.saved(PARENT), [(CHILD, "parent_probe", "Contracts")])

	def test_removing_a_link_on_a_custom_form_drops_it(self):
		call(**change(PARENT, [CONTRACTS]))
		call(**change(PARENT, []))
		self.assertEqual(self.saved(PARENT), [])

	def test_a_second_patch_run_changes_nothing(self):
		before = frappe.db.get_value("Server Script", "Docu: Document Links", "modified")
		patch.execute()
		self.assertEqual(frappe.db.get_value("Server Script", "Docu: Document Links", "modified"), before)
