# Copyright (c) 2026, one-fm and contributors
"""A Process Owner applies Logix proposals to their own scripts and cannot write code directly."""

from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import server_scripts
from processa.tests.test_process_owner_own_maps import make_owner


def propose(code):
	server_scripts.remember_proposals(
		[SimpleNamespace(name="onefm.script_diff", value={"modified_script": code})]
	)


class TestApplyLogixProposal(FrappeTestCase):
	def setUp(self):
		self.owner, self.other = make_owner(), make_owner()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(self.owner)
		self.name = f"Zz Apply {frappe.generate_hash(length=8)}"
		self.code = f"result = '{self.name}'"

	def test_a_proposal_is_applied_and_updated(self):
		propose(self.code)
		server_scripts.apply_logix_proposal(self.name, self.code)
		propose(self.code + " + '2'")
		server_scripts.apply_logix_proposal(self.name, self.code + " + '2'")
		self.assertEqual(frappe.db.get_value("Server Script", self.name, "script"), self.code + " + '2'")

	def test_code_logix_did_not_propose_is_refused(self):
		self.assertRaises(frappe.PermissionError, server_scripts.apply_logix_proposal, self.name, self.code)

	def test_another_owners_script_is_refused(self):
		propose(self.code)
		server_scripts.apply_logix_proposal(self.name, self.code)
		frappe.set_user(self.other)
		propose("result = 1")
		self.assertRaises(frappe.PermissionError, server_scripts.apply_logix_proposal, self.name, "result = 1")

	def test_direct_writes_need_a_script_role(self):
		self.assertFalse(server_scripts.can_edit_scripts())
		self.assertRaises(
			frappe.PermissionError, server_scripts.create_server_script, self.name, "API", self.code
		)
		self.assertRaises(frappe.PermissionError, server_scripts.update_server_script, self.name, self.code)
