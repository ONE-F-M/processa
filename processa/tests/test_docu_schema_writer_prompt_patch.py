# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""The prompt patch tells the Docu Schema Writer to describe a DocType change as a proposal."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_schema_writer_proposes_instead_of_reporting_changes as patch_module


class TestSchemaWriterPromptPatch(FrappeTestCase):
	def run_patch(self, prompt):
		with (
			patch.object(patch_module.frappe.db, "get_value", side_effect=["CFG", prompt]),
			patch.object(patch_module.frappe.db, "set_value") as set_value,
		):
			patch_module.execute()
		return set_value

	def test_the_example_reply_becomes_a_proposal_and_the_rule_is_added(self):
		set_value = self.run_patch(f"intro\n{patch_module.OLD_DASH}\noutro")
		written = set_value.call_args.args[3]
		self.assertIn("I've proposed a field", written)
		self.assertNotIn("I've added a field", written)
		self.assertIn("Never say you made, added, hid", written)

	def test_a_prompt_already_changed_is_left_alone(self):
		self.assertFalse(self.run_patch("I've proposed a field already").called)
