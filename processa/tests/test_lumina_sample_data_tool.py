import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import validate_script
from processa.patches.v1_0.add_lumina_sample_data_tool import SCRIPT_FILE

SCRIPT = SCRIPT_FILE.read_text()


def _set_production(value: int):
	frappe.db.set_single_value("ONEFM General Setting", "is_production", value)


def _run(**task_data) -> dict:
	result = {}
	exec(SCRIPT, {"frappe": frappe, "_": frappe._, "task_data": task_data, "result": result})
	return result["output"]


def _note(title: str) -> dict:
	return {"title": title, "content": "sample"}


def _titles(names: list) -> list:
	return sorted(frappe.db.get_value("Note", name, "title") for name in names)


class TestLuminaSampleDataTool(FrappeTestCase):
	def test_script_passes_the_gate(self):
		self.assertEqual(validate_script(SCRIPT)["violations"], [])

	def test_refused_on_production(self):
		_set_production(1)
		title = frappe.generate_hash(length=10)
		output = _run(doctype="Note", documents=[_note(title)])
		self.assertIn("error", output)
		self.assertFalse(frappe.db.exists("Note", {"title": title}))

	def test_creates_documents_off_production(self):
		_set_production(0)
		titles = [frappe.generate_hash(length=10) for _ in range(2)]
		output = _run(doctype="Note", documents=[_note(t) for t in titles])
		self.assertEqual(output["errors"], [])
		self.assertEqual(_titles(output["created"]), sorted(titles))

	def test_rejects_more_than_the_cap(self):
		_set_production(0)
		documents = [_note(frappe.generate_hash(length=10)) for _ in range(26)]
		self.assertIn("error", _run(doctype="Note", documents=documents))

	def test_one_bad_document_does_not_lose_the_others(self):
		_set_production(0)
		title = frappe.generate_hash(length=10)
		output = _run(doctype="Note", documents=[_note(title), {}])
		self.assertEqual(_titles(output["created"]), [title])
		self.assertEqual(output["errors"][0]["index"], 1)

	def test_requires_create_permission(self):
		_set_production(0)
		with self.set_user("Guest"):
			output = _run(doctype="Email Account", documents=[{"email_account_name": "Sample Account"}])
		self.assertIn("error", output)
		self.assertFalse(frappe.db.exists("Email Account", "Sample Account"))
