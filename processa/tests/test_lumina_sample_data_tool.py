from unittest.mock import patch

import frappe
from frappe.model.document import Document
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


ATTACH_DOCTYPE = "Sample Attach Test"


def _make_attach_doctype():
	if frappe.db.exists("DocType", ATTACH_DOCTYPE):
		return
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": ATTACH_DOCTYPE,
			"module": "Custom",
			"custom": 1,
			"fields": [
				{"label": "Title", "fieldname": "title", "fieldtype": "Data", "reqd": 1},
				{"label": "Attachment", "fieldname": "attachment", "fieldtype": "Attach", "reqd": 1},
				{"label": "Review Copy", "fieldname": "review_copy", "fieldtype": "Attach"},
			],
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}],
		}
	).insert()


class TestLuminaSampleDataTool(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_make_attach_doctype()

	@classmethod
	def tearDownClass(cls):
		frappe.delete_doc("DocType", ATTACH_DOCTYPE, force=True)
		super().tearDownClass()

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

	def test_mandatory_attachment_is_filled_with_a_valid_pdf_in_both_modes(self):
		_set_instance_type("Local")
		for direct in (False, True):
			with self.subTest(direct=direct):
				output = _run(doctype=ATTACH_DOCTYPE, documents=[{"title": "sample"}], direct=direct)
				self.assertEqual(output["errors"], [])
				name = output["created"][0]
				url = frappe.db.get_value(ATTACH_DOCTYPE, name, "attachment")
				file_doc = frappe.get_doc("File", {"file_url": url})
				with open(file_doc.get_full_path(), "rb") as pdf_file:
					content = pdf_file.read()
				self.assertTrue(content.startswith(b"%PDF-"))
				self.assertTrue(content.rstrip().endswith(b"%%EOF"))
				self.assertEqual(file_doc.attached_to_name, name)
				self.assertEqual(file_doc.attached_to_field, "attachment")

	def test_a_user_supplied_file_replaces_the_dummy(self):
		_set_instance_type("Local")
		supplied = frappe.get_doc(
			{"doctype": "File", "file_name": "supplied.txt", "content": b"supplied", "is_private": 1}
		).insert()
		before = frappe.db.count("File", {"file_name": "sample_attachment.pdf"})
		output = _run(doctype=ATTACH_DOCTYPE, documents=[{"title": "sample"}], attachment_url=supplied.file_url)
		self.assertEqual(output["errors"], [])
		name = output["created"][0]
		self.assertEqual(frappe.db.get_value(ATTACH_DOCTYPE, name, "attachment"), supplied.file_url)
		self.assertEqual(frappe.db.count("File", {"file_name": "sample_attachment.pdf"}), before)

	def test_attach_fields_fills_an_attachment_that_is_not_mandatory(self):
		_set_instance_type("Local")
		output = _run(
			doctype=ATTACH_DOCTYPE, documents=[{"title": "sample"}], attach_fields=["review_copy"], direct=True
		)
		name = output["created"][0]
		self.assertTrue(frappe.db.get_value(ATTACH_DOCTYPE, name, "review_copy"))

	def test_defaults_apply_to_every_document_that_has_the_field(self):
		_set_instance_type("Local")
		titles = [frappe.generate_hash(length=10) for _ in range(2)]
		output = _run(
			doctype="Note",
			documents=[{"title": titles[0]}, {"title": titles[1], "content": "own"}],
			defaults={"content": "from defaults", "no_such_field": 1},
		)
		self.assertEqual(output["errors"], [])
		contents = {frappe.db.get_value("Note", n, "title"): frappe.db.get_value("Note", n, "content") for n in output["created"]}
		self.assertEqual(contents[titles[0]], "from defaults")
		self.assertEqual(contents[titles[1]], "own")

	def test_defaults_fill_a_mandatory_field_so_it_is_not_reported_missing(self):
		_set_instance_type("Local")
		output = _run(doctype="Note", documents=[{"content": "sample"}], defaults={"title": "from defaults"}, direct=True)
		self.assertEqual(output["errors"], [])
		self.assertEqual(frappe.db.get_value("Note", output["created"][0], "title"), "from defaults")

	def test_requires_create_permission(self):
		_set_instance_type("Local")
		with self.set_user("Guest"):
			output = _run(doctype="Email Account", documents=[{"email_account_name": "Sample Account"}])
		self.assertIn("error", output)
		self.assertFalse(frappe.db.exists("Email Account", "Sample Account"))

	def test_a_field_the_user_cannot_write_is_reported_as_ignored(self):
		_set_instance_type("Local")
		email = "sample_data_tester@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Tester", "send_welcome_email": 0, "user_type": "System User"}
			).insert().add_roles("Desk User")
		with self.set_user(email):
			output = _run(doctype="Note", documents=[{"title": frappe.generate_hash(length=10), "public": 1}])
		name = output["created"][0]
		self.assertEqual(frappe.db.get_value("Note", name, "public"), 0)
		self.assertEqual(output["ignored_fields"], [{"name": name, "fields": ["public"]}])

	def test_a_permission_denied_insert_falls_back_to_a_direct_insert(self):
		_set_instance_type("Local")
		email = "sample_data_tester@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Tester", "send_welcome_email": 0, "user_type": "System User"}
			).insert().add_roles("Desk User")
		documents = [{"description": "fallback todo", "allocated_to": "Administrator"}]
		with self.set_user(email):
			output = _run(doctype="ToDo", documents=documents)
		self.assertEqual(output["errors"], [])
		self.assertEqual(output["direct_fallbacks"], output["created"])
		self.assertEqual(frappe.db.get_value("ToDo", output["created"][0], "allocated_to"), "Administrator")

	def test_an_error_without_a_message_is_reported_by_its_type(self):
		_set_instance_type("Local")
		with patch.object(Document, "insert", side_effect=frappe.ValidationError):
			output = _run(doctype="Note", documents=[_note("empty error")])
		self.assertEqual(output["errors"], [{"index": 0, "error": "ValidationError"}])
		self.assertEqual(output["direct_fallbacks"], [])
