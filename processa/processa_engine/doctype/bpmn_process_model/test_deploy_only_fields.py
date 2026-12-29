# Copyright (c) 2026, one-fm and contributors
"""Only a deployment changes what a map runs."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.bpmn_process_model.bpmn_process_model import deploy_write

XML = (
	'<?xml version="1.0" encoding="UTF-8"?>'
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="D" '
	'targetNamespace="http://bpmn.io/schema/bpmn">'
	'<bpmn:process id="{0}" isExecutable="false"><bpmn:startEvent id="S"/></bpmn:process>'
	"</bpmn:definitions>"
)


class TestDeployOnlyFields(FrappeTestCase):
	def setUp(self):
		previous = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "request", previous)
		frappe.local.request = frappe._dict(method="POST")

	def make_model(self, **values):
		key = frappe.generate_hash(length=8)
		doc = frappe.get_doc(
			{"doctype": "BPMN Process Model", "title": key, "bpmn_xml": XML.format(f"P_{key}"), **values}
		)
		doc.flags.skip_editability_check = True
		return doc.insert(ignore_permissions=True)

	def test_insert_keeps_no_spec(self):
		doc = self.make_model(serialized_spec='{"a": 1}', is_active=1, version=7)
		self.assertFalse(doc.serialized_spec)
		self.assertEqual((doc.is_active, doc.version), (0, 0))

	def test_save_refuses_deploy_fields(self):
		for field, value in (("serialized_spec", '{"a": 1}'), ("is_active", 1), ("version", 3)):
			doc = self.make_model()
			doc.set(field, value)
			doc.flags.skip_editability_check = True
			self.assertRaises(frappe.PermissionError, doc.save, ignore_permissions=True)

	def test_plain_save_and_deploy_write_pass(self):
		doc = self.make_model()
		doc.description = "changed"
		doc.flags.skip_editability_check = True
		doc.save(ignore_permissions=True)
		doc.is_active = 1
		with deploy_write():
			doc.save(ignore_permissions=True)
		self.assertEqual(doc.is_active, 1)
