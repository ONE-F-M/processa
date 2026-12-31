# Copyright (c) 2026, one-fm and contributors
"""Docu's field editor sets a default value on an existing or an added field and says when it could not."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_field_properties
from processa.patches.v1_0 import docu_sets_a_field_default as fix
from processa.patches.v1_0 import seed_docu_default_case as seed

PROBE = "Docu Default Probe"
# The live edit script and library around the lines the patch changes.
SCRIPT = (
	'    _lines = []\n    reply = ""\n    _removed = []\n    _retyped = []\n    _unsaved = []\n'
	'                _new = {"fieldname": _schema.fieldname_from_label(_label, _labels), "label": _label}\n'
	"    if _lines and not reply:\n"
)
LIBRARY = (
	'\t\tif prop in ("depends_on", "label"):\n'
	'\twords = {\n\t\t"label": "label",\n\t\t"read_only": "read-only setting",\n\t}\n'
)

_LIB = {"frappe": frappe}
exec(fix.LIB_FUNCTIONS, _LIB)
default_for_new_field = _LIB["default_for_new_field"]
new_default_lines = _LIB["new_default_lines"]


class TestApplyFieldDefault(FrappeTestCase):
	def setUp(self):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": PROBE,
				"module": "Processa Engine",
				"custom": 1,
				"fields": [
					{"fieldname": "request_type", "fieldtype": "Data", "label": "Request Type"},
					{"fieldname": "urgency", "fieldtype": "Select", "label": "Urgency", "options": "Normal\nUrgent"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1}],
			}
		).insert(ignore_permissions=True)  # perms: test fixture

	def tearDown(self):
		frappe.delete_doc("DocType", PROBE, force=True, ignore_permissions=True)  # perms: test fixture
		frappe.db.commit()

	def test_a_default_on_an_existing_field_is_saved_and_listed(self):
		lines = apply_field_properties(PROBE, [{"fieldname": "request_type", "property": "default", "value": "General"}])
		self.assertEqual(lines, ["Request Type now defaults to General."])
		self.assertEqual(frappe.get_meta(PROBE).get_field("request_type").default, "General")

	def test_a_default_that_is_a_listed_choice_is_saved(self):
		lines = apply_field_properties(PROBE, [{"fieldname": "urgency", "property": "default", "value": "Normal"}])
		self.assertEqual(lines, ["Urgency now defaults to Normal."])
		self.assertEqual(frappe.get_meta(PROBE).get_field("urgency").default, "Normal")

	def test_a_default_that_is_not_a_choice_is_refused_and_nothing_else_changes(self):
		changes = [
			{"fieldname": "request_type", "property": "reqd", "value": 1},
			{"fieldname": "urgency", "property": "default", "value": "Critical"},
		]
		with self.assertRaises(frappe.ValidationError) as caught:
			apply_field_properties(PROBE, changes)
		message = str(caught.exception)
		self.assertIn("was not set because Critical is not one of its choices (Normal, Urgent)", message)
		self.assertNotIn("Done", message)
		meta = frappe.get_meta(PROBE)
		self.assertFalse(meta.get_field("urgency").default)
		self.assertFalse(meta.get_field("request_type").reqd)

	def test_an_empty_default_clears_it(self):
		apply_field_properties(PROBE, [{"fieldname": "urgency", "property": "default", "value": "Urgent"}])
		lines = apply_field_properties(PROBE, [{"fieldname": "urgency", "property": "default", "value": ""}])
		self.assertEqual(lines, ["Urgency has no default value."])

	def test_the_reply_for_an_added_field_default_is_read_back_from_the_saved_form(self):
		frappe.db.set_value("DocField", {"parent": PROBE, "fieldname": "urgency"}, "default", "Normal")
		frappe.clear_cache(doctype=PROBE)
		done, missed = new_default_lines(PROBE, [("urgency", "Urgency", "Normal"), ("request_type", "Request Type", "X")])
		self.assertEqual(done, ["Urgency now defaults to Normal."])
		self.assertEqual(missed, ["The default for Request Type was not saved."])


class TestDefaultForNewField(FrappeTestCase):
	def test_a_listed_choice_is_passed_through(self):
		op = {"label": "Urgency", "fieldtype": "Select", "options": "Normal\nUrgent", "default": "Normal"}
		self.assertEqual(default_for_new_field(op), ("Normal", ""))

	def test_a_default_that_is_not_a_choice_is_dropped_with_the_reason(self):
		op = {"label": "Urgency", "fieldtype": "Select", "options": "Normal\nUrgent", "default": "Critical"}
		value, note = default_for_new_field(op)
		self.assertEqual(value, "")
		self.assertEqual(
			note, "The default for Urgency was not set because Critical is not one of its choices (Normal, Urgent)."
		)

	def test_no_default_gives_nothing(self):
		self.assertEqual(default_for_new_field({"label": "Urgency", "fieldtype": "Select"}), ("", ""))

	def test_a_text_field_keeps_any_default(self):
		self.assertEqual(default_for_new_field({"label": "Note", "fieldtype": "Data", "default": "n/a"}), ("n/a", ""))


class TestDefaultPatch(FrappeTestCase):
	def test_the_script_carries_the_default_and_reports_one_it_could_not_set(self):
		script = fix.patched_script(SCRIPT)
		self.assertIn("_schema.default_for_new_field(_op)", script)
		self.assertIn("_defaults = []", script)
		self.assertLess(script.index("_schema.new_default_lines"), script.index("if _lines and not reply:"))
		self.assertEqual(fix.patched_script(script), script)

	def test_a_script_missing_an_anchor_is_left_alone(self):
		self.assertEqual(fix.patched_script("no anchors"), "no anchors")

	def test_the_library_gains_the_functions_and_default_read_back_once(self):
		library = fix.patched_library(LIBRARY)
		self.assertIn("def default_for_new_field", library)
		self.assertIn('if prop in ("depends_on", "label", "default"):', library)
		self.assertIn('"default": "default value"', library)
		self.assertEqual(fix.patched_library(library), library)
		self.assertEqual(fix.patched_library("no anchors"), "no anchors")

	def test_the_prompt_gets_the_default_rule_before_the_response_format_once(self):
		prompt = fix.patched_prompt("Allowed.\n\nRespond with ONLY a JSON object:\n{}")
		self.assertIn("add_field takes an optional default key", prompt)
		self.assertIn("set_property takes the property default", prompt)
		self.assertLess(prompt.index("default key"), prompt.index("Respond with ONLY"))
		self.assertEqual(fix.patched_prompt(prompt), prompt)
		self.assertEqual(fix.patched_prompt("no anchor"), "no anchor")


class TestDefaultEvalCase(FrappeTestCase):
	def test_the_case_asks_the_urgency_request_on_a_form_with_request_type(self):
		(case,) = seed.CASES
		self.assertIn("Urgency", case["prompt"])
		self.assertIn("default to Normal", case["prompt"])
		self.assertEqual(case["context"], {"doctype": seed.DEFAULT_PROBE})
