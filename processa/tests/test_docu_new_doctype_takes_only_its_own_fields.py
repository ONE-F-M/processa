# Copyright (c) 2026, one-fm and contributors
"""A result under a new name keeps nothing of the open DocType; an edit still merges with it."""

from textwrap import dedent

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_new_doctype_takes_only_its_own_fields as patch


def run(name: str, opened: str = "Lead") -> tuple:
	"""The baseline, open DocType and turn updates the patched review step is left with."""
	updates = []
	scope = {
		"turn": {"doctype": opened},
		"candidate": {"doctype_name": name},
		"context_docname": "CONV",
		"_baseline": {"fields": [{"fieldname": "first_name"}]},
		"_existing_fieldnames": {"first_name"},
		"update_turn": lambda conversation, **values: updates.append(values),
	}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(dedent(patch.REVIEW_NEW), scope)
	return scope["_baseline"], scope["_target_dt"], scope["_existing_fieldnames"], updates


class TestDocuNewDocTypeTakesOnlyItsOwnFields(FrappeTestCase):
	def test_a_new_name_drops_the_open_doctype(self):
		self.assertEqual(run("Lead V2"), (None, "", set(), [{"intent": "CREATE"}]))

	def test_an_edit_keeps_the_open_doctype_as_its_baseline(self):
		for name in ("Lead", "lead ", ""):
			baseline, opened, fieldnames, updates = run(name)
			self.assertEqual((opened, fieldnames, updates), ("Lead", {"first_name"}, []), name)
			self.assertTrue(baseline, name)
