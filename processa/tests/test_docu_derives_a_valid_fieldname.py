# Copyright (c) 2026, one-fm and contributors
"""Docu names an added field from its label with a valid fieldname and says plainly why a refused field was refused."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.docu.validators import RESERVED_FIELDNAMES, validate_doctype_ir
from processa.patches.v1_0 import docu_derives_a_valid_fieldname_for_an_added_field as fix

LABEL = "DSOT bag required for deployment?"
REFUSED = (
	"The form has problems that must be fixed first:<br>field #3: fieldname 'dsot_bag_required_for_deployment?' "
	"must be snake_case (lowercase letters, digits, underscores; starting with a letter)."
)
# The live edit script around the four lines the patch changes.
SCRIPT = (
	'                _label = (_op.get("label") or "").strip()\n'
	"                if frappe.scrub(_label) in _labels:\n"
	"                    continue\n"
	'                _new = {"fieldname": frappe.scrub(_label), "label": _label}\n'
	"            except frappe.ValidationError as e:\n"
	"                reply = frappe.utils.strip_html(str(e)).strip()\n"
)


_LIB = {"frappe": frappe, "reserved_fieldnames": lambda: RESERVED_FIELDNAMES}
exec(fix.LIB_FUNCTIONS, _LIB)
fieldname_from_label = _LIB["fieldname_from_label"]
plain_validation_reply = _LIB["plain_validation_reply"]


def _form(fieldname):
	return {"doctype_name": "Probe", "fields": [{"fieldname": fieldname, "label": LABEL, "fieldtype": "Check"}]}


class TestFieldnameFromLabel(FrappeTestCase):
	def test_a_trailing_question_mark_is_removed(self):
		self.assertEqual(fieldname_from_label(LABEL, {}), "dsot_bag_required_for_deployment")

	def test_punctuation_brackets_and_accents_are_replaced(self):
		self.assertEqual(fieldname_from_label("Article 44 Clause (Arabic)", {}), "article_44_clause_arabic")
		self.assertEqual(fieldname_from_label("Caf\u00e9 - Name / Code", {}), "cafe_name_code")

	def test_the_name_starts_with_a_letter(self):
		self.assertEqual(fieldname_from_label("2nd Approver", {}), "field_2nd_approver")
		self.assertEqual(fieldname_from_label("\u0645\u0631\u062d\u0628\u0627", {}), "field")

	def test_a_name_already_on_the_form_gets_a_numeric_suffix(self):
		self.assertEqual(fieldname_from_label("Remarks?", {"remarks": "Remarks"}), "remarks_2")
		self.assertEqual(fieldname_from_label("Remarks", {"remarks": "", "remarks_2": ""}), "remarks_3")

	def test_a_reserved_name_gets_a_numeric_suffix(self):
		self.assertEqual(fieldname_from_label("Name", {}), "name_2")

	def test_every_derived_name_passes_the_strict_validator_the_raw_label_name_fails(self):
		self.assertTrue(validate_doctype_ir(_form(fieldname_from_label(LABEL, {})))["valid"])
		self.assertFalse(validate_doctype_ir(_form("dsot_bag_required_for_deployment?"))["valid"])


class TestPlainValidationReply(FrappeTestCase):
	def test_the_reply_names_the_requested_change_and_the_label_not_a_field_number(self):
		fields = [{"label": "A"}, {"label": "B"}, {"label": LABEL}]
		reply = plain_validation_reply(REFUSED, fields, [f"{LABEL} (Check)"])
		self.assertIn(f"I could not add {LABEL} (Check).", reply)
		self.assertIn(f"{LABEL}: fieldname 'dsot_bag_required_for_deployment?' must be snake_case", reply)
		self.assertNotIn("#3", reply)
		self.assertNotIn("<br>", reply)

	def test_a_refusal_with_no_added_field_still_reads_as_a_plain_sentence(self):
		reply = plain_validation_reply(REFUSED, [{"label": "A"}, {"label": "B"}, {"label": "C"}], [])
		self.assertTrue(reply.startswith("I could not make that change."))

	def test_any_other_message_is_returned_as_text(self):
		self.assertEqual(plain_validation_reply("<b>Status</b> cannot become Attach.", [], []), "Status cannot become Attach.")


class TestEditScriptPatch(FrappeTestCase):
	def test_the_script_derives_the_name_and_replies_with_the_labelled_problem(self):
		script = fix.patched_script(SCRIPT)
		self.assertNotIn("frappe.scrub(_label)", script)
		self.assertIn('"fieldname": _schema.fieldname_from_label(_label, _labels)', script)
		self.assertIn("_schema.plain_validation_reply(str(e), _fields, [_a[3] for _a in _added])", script)

	def test_the_library_gains_the_functions_once(self):
		library = fix.patched_library("def reserved_fieldnames():\n\treturn set()\n")
		self.assertIn("def fieldname_from_label", library)
		self.assertIn("def plain_validation_reply", library)
		self.assertEqual(fix.patched_library(library), library)

	def test_a_label_already_on_the_form_is_still_reported_as_present(self):
		self.assertIn("_label.lower() in [str(_v).lower() for _v in _labels.values()]", fix.patched_script(SCRIPT))

	def test_the_patch_applies_once_and_skips_a_script_missing_an_anchor(self):
		once = fix.patched_script(SCRIPT)
		self.assertEqual(fix.patched_script(once), once)
		self.assertEqual(fix.patched_script("no anchors"), "no anchors")
