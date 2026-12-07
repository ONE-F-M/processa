import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_validator import validate_script
from processa.patches.v1_0.add_lumina_sample_data_tool import SCRIPT_FILE

SCRIPT = SCRIPT_FILE.read_text()
REFUSAL = "Sample data creation is only available on local and staging environments."


def _set_instance_type(value: str):
	frappe.db.set_single_value("Processa Settings", "instance_type", value)


def _clear_instance_type():
	frappe.db.delete("Singles", {"doctype": "Processa Settings", "field": "instance_type"})
	frappe.clear_cache(doctype="Processa Settings")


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
		_set_instance_type("Production")
		title = frappe.generate_hash(length=10)
		output = _run(doctype="Note", documents=[_note(title)])
		self.assertEqual(output["error"], REFUSAL)
		self.assertFalse(frappe.db.exists("Note", {"title": title}))

	def test_refused_when_instance_type_is_not_set(self):
		_clear_instance_type()
		title = frappe.generate_hash(length=10)
		output = _run(doctype="Note", documents=[_note(title)])
		self.assertEqual(output["error"], REFUSAL)
		self.assertFalse(frappe.db.exists("Note", {"title": title}))

	def test_runs_on_local_staging_and_ba(self):
		for instance_type in ("Local", "Staging", "BA"):
			with self.subTest(instance_type=instance_type):
				_set_instance_type(instance_type)
				title = frappe.generate_hash(length=10)
				output = _run(doctype="Note", documents=[_note(title)])
				self.assertEqual(output["errors"], [])
				self.assertEqual(_titles(output["created"]), [title])

	def test_creates_documents_on_local(self):
		_set_instance_type("Local")
		titles = [frappe.generate_hash(length=10) for _ in range(2)]
		output = _run(doctype="Note", documents=[_note(t) for t in titles])
		self.assertEqual(output["errors"], [])
		self.assertEqual(_titles(output["created"]), sorted(titles))

	def test_rejects_more_than_the_cap(self):
		_set_instance_type("Local")
		documents = [_note(frappe.generate_hash(length=10)) for _ in range(26)]
		self.assertIn("error", _run(doctype="Note", documents=documents))

	def test_one_bad_document_does_not_lose_the_others(self):
		_set_instance_type("Local")
		title = frappe.generate_hash(length=10)
		output = _run(doctype="Note", documents=[_note(title), {}])
		self.assertEqual(_titles(output["created"]), [title])
		self.assertEqual(output["errors"][0]["index"], 1)

	def test_direct_insert_skips_a_validation_the_normal_insert_enforces(self):
		_set_instance_type("Local")
		event = {
			"subject": "sample",
			"event_type": "Private",
			"starts_on": "2026-12-02 10:00:00",
			"ends_on": "2026-12-01 10:00:00",
		}
		self.assertEqual(_run(doctype="Event", documents=[event])["created"], [])
		output = _run(doctype="Event", documents=[event], direct=True)
		self.assertEqual(output["errors"], [])
		self.assertEqual(len(output["created"]), 1)

	def test_direct_insert_keeps_status_owner_and_child_rows(self):
		_set_instance_type("Local")
		event = {
			"subject": "sample",
			"event_type": "Private",
			"starts_on": "2026-12-01 10:00:00",
			"status": "Closed",
			"event_participants": [{"reference_doctype": "User", "reference_docname": "Administrator"}],
		}
		name = _run(doctype="Event", documents=[event], direct=True)["created"][0]
		self.assertEqual(frappe.db.get_value("Event", name, "status"), "Closed")
		self.assertEqual(frappe.db.get_value("Event", name, "owner"), frappe.session.user)
		self.assertEqual(frappe.db.count("Event Participants", {"parent": name}), 1)

	def test_direct_insert_names_the_missing_mandatory_field(self):
		_set_instance_type("Local")
		output = _run(doctype="Note", documents=[{"content": "sample"}], direct=True)
		self.assertEqual(output["created"], [])
		self.assertEqual(output["errors"][0]["missing_fields"], ["title"])

	def test_direct_insert_names_a_missing_link_and_inserts_nothing(self):
		_set_instance_type("Local")
		user = "nobody.sample@example.com"
		permission = {"allow": "User", "user": user, "for_value": "Administrator"}
		output = _run(doctype="User Permission", documents=[permission], direct=True)
		self.assertEqual(output["errors"][0]["missing_links"][0]["field"], "user")
		self.assertFalse(frappe.db.exists("User Permission", {"user": user}))

	def test_requires_create_permission(self):
		_set_instance_type("Local")
		with self.set_user("Guest"):
			output = _run(doctype="Email Account", documents=[{"email_account_name": "Sample Account"}])
		self.assertIn("error", output)
		self.assertFalse(frappe.db.exists("Email Account", "Sample Account"))
