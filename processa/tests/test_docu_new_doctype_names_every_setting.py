# Copyright (c) 2026, one-fm and contributors
"""A new DocType proposed over an open one carries none of its settings into the builder."""

from textwrap import dedent

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_new_doctype_names_every_setting as patch
from processa.tests.test_docu_new_doctype_takes_only_its_own_fields import (
	NEW,
	OPEN,
	REVIEW,
	listed_fields,
	script,
	turn,
)


def settled(opened: str, target: str, candidate: dict) -> dict:
	scope = {"frappe": frappe, "turn": {"doctype": opened}, "_target_dt": target, "candidate": candidate}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(dedent(patch.BLANK_SETTINGS), scope)
	return scope["candidate"]


class TestNewDocTypeNamesEverySetting(FrappeTestCase):
	def test_a_new_name_blanks_the_open_doctypes_settings(self):
		out = settled("Lead", "", {"module": "Core", "is_submittable": 1})
		self.assertEqual((out["search_fields"], out["title_field"], out["permissions"]), ("", "", []))
		self.assertEqual((out["app"], out["is_submittable"]), ("frappe", 1))

	def test_an_edit_and_a_plain_create_are_left_alone(self):
		for opened, target in (("Lead", "Lead"), ("", "")):
			self.assertEqual(settled(opened, target, {"module": "Core"}), {"module": "Core"})

	def test_the_sites_own_review_step_sends_the_blank_settings(self):
		if "_new_name" not in script(REVIEW) or not frappe.db.exists("DocType", OPEN):
			self.skipTest("this site has no patched Docu map, or no Lead DocType")
		patch.execute()
		ir = turn(NEW, listed_fields())["doctype_ir"]
		self.assertEqual((ir.get("search_fields"), ir.get("title_field"), ir.get("links")), ("", "", []))
