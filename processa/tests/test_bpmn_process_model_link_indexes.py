# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Large tables that link to BPMN Process Model index that column, so renaming a model does not scan them."""

import frappe
from frappe.model.rename_doc import get_link_fields
from frappe.tests.utils import FrappeTestCase

INDEXED = {
	"BPMN Process Instance": "process_model",
	"AI Agent Run": "process_model",
	"AI Memory": "process_model",
	"BPMN Diagram Version": "model",
}


class TestBpmnProcessModelLinkIndexes(FrappeTestCase):
	def test_each_large_table_indexes_its_process_model_link(self):
		for doctype, fieldname in INDEXED.items():
			field = frappe.get_meta(doctype).get_field(fieldname)
			self.assertEqual(field.options, "BPMN Process Model")
			self.assertTrue(field.search_index, f"{doctype}.{fieldname} has no index")

	def test_every_link_on_an_indexed_table_is_covered(self):
		for link in get_link_fields("BPMN Process Model"):
			if link["parent"] in INDEXED:
				self.assertEqual(link["fieldname"], INDEXED[link["parent"]])
