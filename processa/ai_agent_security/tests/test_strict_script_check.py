import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.category_seed import CATEGORIES, add_safe_names
from processa.ai_agent_security.code_checks.script_categories import clear_category_cache
from processa.ai_agent_security.code_checks.script_validator import inspect_script

ACCEPTED = """
db = frappe.db
rows = frappe.get_all("ToDo", pluck="name")
def clean(value):
	return str(value).strip().lower()
result = {"names": [clean(r) for r in rows], "count": len(rows), "first": db.get_value("ToDo", rows[0])}
"""
REFUSED = {
	"frappe.render_template('x')": "frappe.render_template",
	"doc.db_insert()": "db_insert",
	"print(1)": "print",
	"f = open": "open",
	"run([frappe])": "frappe",
	"task_data['run']()": "dynamic_call",
	"import uuid\nuuid.os.getcwd()": "module_attribute",
	"frappe.desk.anything.delete()": "frappe.desk.anything.delete",
}


class TestStrictScriptCheck(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		add_safe_names()

	@classmethod
	def tearDownClass(cls):
		super().tearDownClass()
		clear_category_cache()

	def test_listed_names_are_accepted(self):
		self.assertEqual(inspect_script(ACCEPTED, strict=True), [])

	def test_an_unlisted_name_is_refused_only_in_strict_mode(self):
		for code, name in REFUSED.items():
			with self.subTest(code=code):
				self.assertIn(name, [f["name"] for f in inspect_script(code, strict=True)])
		self.assertEqual(inspect_script("print(1)\ndoc.anything()"), [])

	def test_an_approval_covers_an_unlisted_name(self):
		self.assertEqual(inspect_script("print(1)", frozenset({"print"}), strict=True), [])

	def test_a_fresh_site_can_seed_every_category(self):
		names = [row["dotted_name"] for category in CATEGORIES for row in category["names"]]

		self.assertEqual(len(names), len(set(names)))

	def test_adding_the_safe_names_again_changes_nothing(self):
		before = frappe.db.count("Script Import Category Name")

		add_safe_names()

		self.assertEqual(frappe.db.count("Script Import Category Name"), before)
