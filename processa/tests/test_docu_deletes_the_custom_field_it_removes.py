# Copyright (c) 2026, one-fm and contributors
"""A field Docu removes is deleted from the form, and a field that stays is never reported as removed."""

from textwrap import dedent

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_deletes_the_custom_field_it_removes as patch

FIELD = "docu_delete_probe"


def run(block: str, **scope) -> dict:
	scope = {"frappe": frappe, "doctype": "ToDo", "_lines": [], "_unsaved": [], "_removed": [], "_retyped": [], "reply": "", **scope}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(dedent(block), scope)
	return scope


class TestDocuDeletesTheCustomFieldItRemoves(FrappeTestCase):
	def tearDown(self):
		frappe.delete_doc_if_exists("Custom Field", f"ToDo-{FIELD}")
		frappe.db.commit()
		super().tearDown()

	def test_a_removed_custom_field_is_deleted(self):
		create_custom_field("ToDo", {"fieldname": FIELD, "label": "Probe", "fieldtype": "Data"})
		scope = run(patch.VERIFY, _removed=[(FIELD, "Probe")])
		self.assertFalse(frappe.db.exists("Custom Field", f"ToDo-{FIELD}"))
		self.assertEqual((scope["_lines"], scope["_unsaved"]), (["Removed Probe"], []))

	def test_a_standard_field_stays_and_is_not_reported_removed(self):
		scope = run(patch.VERIFY, _removed=[("priority", "Priority")])
		self.assertEqual(scope["_lines"], [])
		self.assertIn("could not remove Priority", scope["_unsaved"][0])

	def test_the_reply_says_done_only_when_everything_was_saved(self):
		self.assertTrue(run(patch.REPLY, _lines=["Removed Probe"])["reply"].startswith("Done."))
		part = run(patch.REPLY, _lines=["Removed Probe"], _unsaved=["I could not remove Priority."])["reply"]
		self.assertNotIn("Done", part)
		self.assertEqual(run(patch.REPLY, _unsaved=["Kept."])["reply"], "Kept.")

	def test_a_type_change_that_did_not_save_is_not_reported_as_changed(self):
		scope = run(patch.VERIFY, _retyped=[("priority", "Data", "Changed Priority")])
		self.assertEqual(scope["_lines"], [])
		self.assertIn("was not changed", scope["_unsaved"][0])

	def test_a_proposal_only_save_skips_the_delete(self):
		self.assertIn('!= "applied"', patch.STATUS_NEW)
		self.assertTrue(patch.SAVED_NEW.startswith(patch.VERIFY))
