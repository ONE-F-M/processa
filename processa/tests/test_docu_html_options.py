"""The Docu gate rejects malformed HTML in an HTML field's options and keeps help text in the description."""
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.docu.validators import validate_doctype_ir
from processa.tests.library import library

# The options saved by run 1divedr1qr, cut off at title='"Key.
CUT_OFF = "<p>Top candidates want to know why. <span title='\"Key"
VALID = '<p>Why join us? <span title="Key questions: a, b">i</span></p>'


def _ir(*fields):
	base = [{"fieldname": "evp_response", "fieldtype": "Long Text", "label": "Employee Value Proposition"}]
	return {"doctype_name": "Intake Probe", "module": "Processa Engine", "fields": [*base, *fields]}


def _html(options):
	return {"fieldname": "evp_help", "fieldtype": "HTML", "label": "EVP Guidance", "options": options}


class TestDocuHtmlOptions(FrappeTestCase):
	def _both(self):
		return (validate_doctype_ir, library("docu_lib_schema.py").validate_doctype_ir)

	def test_rejects_unbalanced_quote(self):
		for check in self._both():
			for options in (CUT_OFF, "<div title='\"Key>"):
				verdict = check(_ir(_html(options)))
				self.assertFalse(verdict["valid"], options)
				self.assertIn("unbalanced quote", " ".join(verdict["violations"]))
				self.assertIn("HTML field", verdict["fix_hints"][0])

	def test_rejects_malformed_attribute(self):
		for check in self._both():
			for options in ('<div class="a" "stray">x</div>', "<p title='it's'>x</p>"):
				verdict = check(_ir(_html(options)))
				self.assertFalse(verdict["valid"], options)
				self.assertIn("not name=", " ".join(verdict["violations"]))

	def test_accepts_valid_html_and_angle_brackets_in_a_title(self):
		for check in self._both():
			for options in (VALID, '<span title="a <b>x</b>">i</span>', "<p>1 &lt; 2</p>", ""):
				self.assertTrue(check(_ir(_html(options)))["valid"], options)

	def test_help_text_in_description_is_valid(self):
		field = {
			"fieldname": "evp_response",
			"fieldtype": "Long Text",
			"label": "Employee Value Proposition",
			"description": "Please answer: what makes this role attractive?",
		}
		for check in self._both():
			self.assertTrue(check({"doctype_name": "Intake Probe", "module": "Processa Engine", "fields": [field]})["valid"])

	def test_rejects_cut_off_html_in_a_repeating_list_column(self):
		table = {
			"fieldname": "rows",
			"fieldtype": "Table",
			"label": "Rows",
			"child_fields": [
				{"fieldname": "note", "fieldtype": "Data", "label": "Note"},
				_html(CUT_OFF),
			],
		}
		for check in self._both():
			self.assertFalse(check(_ir(table))["valid"])
