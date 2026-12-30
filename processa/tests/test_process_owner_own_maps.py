# Copyright (c) 2026, one-fm and contributors
"""A Process Owner writes the maps of their own processes only."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.bpmn_process_model.bpmn_process_model import has_permission


def make_owner():
	email = f"zz_po_{frappe.generate_hash(length=6)}@example.com"
	frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Po",
			"send_welcome_email": 0,
			"roles": [{"role": "Process Owner"}],
		}
	).insert(ignore_permissions=True)
	return email


class TestProcessOwnerOwnMaps(FrappeTestCase):
	def setUp(self):
		self.owner, self.other = make_owner(), make_owner()
		key = frappe.generate_hash(length=8)
		self.model = frappe.new_doc("BPMN Process Model")
		self.model.title = self.model.process_id = key
		self.model.owner = self.owner

	def test_own_map_is_writable_and_another_owners_is_not(self):
		for ptype in ("write", "create", "delete"):
			self.assertIsNone(has_permission(self.model, ptype, self.owner))
		self.model.insert(ignore_permissions=True)
		frappe.db.set_value("BPMN Process Model", self.model.name, "owner", self.owner)
		self.assertTrue(frappe.has_permission("BPMN Process Model", "write", self.model.name, user=self.owner))
		self.assertFalse(frappe.has_permission("BPMN Process Model", "write", self.model.name, user=self.other))
		self.assertTrue(frappe.has_permission("BPMN Process Model", "read", self.model.name, user=self.other))

	def test_agent_run_is_judged_by_the_person_asking(self):
		self.model.insert(ignore_permissions=True)
		frappe.flags.requesting_user = self.other
		self.addCleanup(frappe.flags.pop, "requesting_user", None)
		self.assertFalse(has_permission(self.model, "write", self.owner))
