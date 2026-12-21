# Copyright (c) 2026, one-fm and contributors
"""Docu aims a show-when change at the section, reads the form back, and only then reports it in plain words."""

import textwrap
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_field_properties
from processa.patches.v1_0 import docu_confirms_a_show_when_change_before_saying_done as fix

PROBE = "Docu Confirm Probe"
SHOW_WHEN_FILLED = {"property": "depends_on", "value": "eval:doc.legal_investigation"}
# The live edit script and prompt around the lines the patch changes.
SCRIPT = "        try:\n            _lines = _lines + apply_field_properties(doctype, _props)\n"
PROMPT = "Display conditions use depends_on. For a section, set depends_on on its Section Break row, matched by label.\n"


_LIB = {"frappe": frappe}
exec(fix.LIB_FUNCTIONS, _LIB)
_SCHEMA = SimpleNamespace(**{k: v for k, v in _LIB.items() if callable(v) and not k.startswith("_")})


def apply_confirmed_properties(doctype, props):
	"""Runs the edit script's patched property lines against a real form."""
	scope = {"doctype": doctype, "_props": props, "_lines": [], "_schema": _SCHEMA}
	scope["apply_field_properties"] = _apply
	exec(textwrap.dedent(fix.CALL_NEW), scope)
	return scope["_lines"]


def _apply(doctype, props):
	return apply_field_properties(doctype, props)


def _probe_fields(extra=()):
	return [
		{"fieldname": "legal_investigation", "fieldtype": "Link", "options": "User", "label": "Legal Investigation"},
		{"fieldname": "needs_cover", "fieldtype": "Check", "label": "Needs Cover"},
		{"fieldname": "investigation_section", "fieldtype": "Section Break", "label": "Investigation Details"},
		{"fieldname": "investigation_details", "fieldtype": "Small Text", "label": "Investigation Details"},
		*extra,
	]


class _Probe(FrappeTestCase):
	extra_fields = ()

	def setUp(self):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": PROBE,
				"module": "Processa Engine",
				"custom": 1,
				"fields": _probe_fields(self.extra_fields),
				"permissions": [{"role": "System Manager", "read": 1, "write": 1}],
			}
		).insert(ignore_permissions=True)  # perms: test fixture

	def tearDown(self):
		frappe.flags.pop("a2a_propose_only", None)
		frappe.delete_doc("DocType", PROBE, force=True, ignore_permissions=True)  # perms: test fixture
		frappe.db.commit()


class TestConfirmedShowWhen(_Probe):
	def test_a_field_sharing_its_label_with_a_section_puts_the_condition_on_the_section(self):
		lines = apply_confirmed_properties(PROBE, [{"fieldname": "investigation_details", **SHOW_WHEN_FILLED}])
		meta = frappe.get_meta(PROBE)
		self.assertEqual(meta.get_field("investigation_section").depends_on, SHOW_WHEN_FILLED["value"])
		self.assertFalse(meta.get_field("investigation_details").depends_on)
		self.assertEqual(lines, ["Investigation Details now shows only when Legal Investigation is filled in."])

	def test_a_field_with_no_section_of_its_name_gets_the_condition_itself(self):
		apply_confirmed_properties(PROBE, [{"fieldname": "needs_cover", **SHOW_WHEN_FILLED}])
		self.assertEqual(frappe.get_meta(PROBE).get_field("needs_cover").depends_on, SHOW_WHEN_FILLED["value"])

	def test_the_reply_uses_plain_words_with_no_eval_text(self):
		cases = {
			"eval:doc.needs_cover": "Investigation Details now shows only when Needs Cover is ticked.",
			"eval:!doc.needs_cover": "Investigation Details is now hidden when Needs Cover is ticked.",
			"eval:doc.legal_investigation=='Administrator'": (
				"Investigation Details now shows only when Legal Investigation is Administrator."
			),
			"": "Investigation Details always shows.",
			"eval:doc.a && doc.b": "Investigation Details now shows only when the condition you gave holds.",
		}
		for value, sentence in cases.items():
			lines = apply_confirmed_properties(
				PROBE, [{"fieldname": "investigation_section", "property": "depends_on", "value": value}]
			)
			self.assertEqual(lines, [sentence])
			self.assertNotIn("eval", lines[0])

	def test_a_change_that_is_not_in_force_after_saving_is_not_reported_as_done(self):
		with patch(
			"processa.tests.test_docu_confirms_a_show_when_change._apply",
			return_value=["Investigation Details shows only when Legal Investigation is ticked."],
		):
			with self.assertRaises(frappe.ValidationError) as caught:
				apply_confirmed_properties(PROBE, [{"fieldname": "investigation_section", **SHOW_WHEN_FILLED}])
		message = str(caught.exception)
		self.assertIn("The change to Investigation Details did not take effect", message)
		self.assertIn("show-when condition", message)
		self.assertNotIn("Done", message)

	def test_a_flag_change_is_confirmed_and_keeps_the_existing_line(self):
		lines = apply_confirmed_properties(PROBE, [{"fieldname": "needs_cover", "property": "reqd", "value": 1}])
		self.assertEqual(lines, ["Needs Cover is now mandatory."])
		self.assertEqual(frappe.get_meta(PROBE).get_field("needs_cover").reqd, 1)

	def test_a_delegated_turn_proposes_the_plain_sentence_and_changes_nothing(self):
		frappe.flags.a2a_propose_only = True
		lines = apply_confirmed_properties(PROBE, [{"fieldname": "investigation_details", **SHOW_WHEN_FILLED}])
		self.assertEqual(
			lines, ["Proposed, not applied: Investigation Details now shows only when Legal Investigation is filled in."]
		)
		self.assertFalse(frappe.get_meta(PROBE).get_field("investigation_section").depends_on)


class TestTwoSectionsShareTheLabel(_Probe):
	extra_fields = (
		{"fieldname": "second_section", "fieldtype": "Section Break", "label": "Investigation Details"},
		{"fieldname": "second_details", "fieldtype": "Data", "label": "Second Details"},
	)

	def test_the_user_is_asked_which_section_instead_of_the_tool_guessing(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			apply_confirmed_properties(PROBE, [{"fieldname": "investigation_details", **SHOW_WHEN_FILLED}])
		self.assertIn("More than one section is called Investigation Details", str(caught.exception))
		self.assertFalse(frappe.get_meta(PROBE).get_field("investigation_section").depends_on)


class TestEditScriptAndPromptPatch(FrappeTestCase):
	def test_the_script_applies_through_the_library_checks(self):
		script = fix.patched_script(SCRIPT)
		self.assertIn("_schema.confirm_properties(doctype, _props, _applied)", script)
		self.assertIn("_schema.aim_at_section(doctype, _p)", script)
		self.assertEqual(fix.patched_script(script), script)
		self.assertEqual(fix.patched_script("no call"), "no call")

	def test_the_library_gains_the_functions_once(self):
		library = fix.patched_library("def reserved_fieldnames():\n\treturn set()\n")
		self.assertIn("def confirm_properties", library)
		self.assertEqual(fix.patched_library(library), library)

	def test_the_prompt_names_the_section_row_for_a_shared_label_once(self):
		prompt = fix.patched_prompt(PROMPT)
		self.assertIn("When a section and a field or table share a label, use the Section Break row", prompt)
		self.assertEqual(fix.patched_prompt(prompt), prompt)
		self.assertEqual(fix.patched_prompt("no anchor"), "no anchor")
