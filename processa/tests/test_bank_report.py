import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.utils import bank_report

CIVIL_ID = "299999999991"
ACCOUNT = "9000000011"
OTHER_ACCOUNT = "9000000012"
CREATED_ACCOUNT = "9000000013"


def make_todo():
	todo = {"doctype": "ToDo", "allocated_to": "Administrator", "description": "bank report"}
	return frappe.get_doc(todo).insert()


def employee_name():
	return frappe.get_all("Employee", filters={"status": "Active"}, pluck="name", limit=1)[0]


class TestBankReport(FrappeTestCase):
	def test_row_statuses(self):
		employee = employee_name()
		frappe.db.set_value("Employee", employee, "one_fm_civil_id", CIVIL_ID)
		seen = set()
		row = {"id_number": CIVIL_ID, "account_number": ACCOUNT}
		self.assertEqual(bank_report._check_row(row, seen), {"status": "ready", "employee": employee})
		self.assertEqual(bank_report._check_row(row, seen)["status"], "account_exists")
		short = {"id_number": "123", "account_number": ACCOUNT}
		self.assertEqual(bank_report._check_row(short, set())["status"], "unreadable")
		unknown = {"id_number": "288888888881", "account_number": OTHER_ACCOUNT}
		self.assertEqual(bank_report._check_row(unknown, set())["status"], "no_employee")

	def test_create_accounts_marks_rows_created(self):
		todo = make_todo()
		employee = employee_name()
		bank = frappe.db.get_value("Bank", {}, "name")
		row = {
			"name": "Test Person",
			"id_number": CIVIL_ID,
			"status": "ready",
			"employee": employee,
			"account_number": CREATED_ACCOUNT,
		}
		batch = {"file": "", "rows": [row]}
		bank_report._save_batch("ToDo", todo.name, batch)
		with patch.object(bank_report, "_start_confirmations") as started:
			result = bank_report.create_accounts("ToDo", todo.name, bank)
		self.assertEqual(result["created"], 1)
		self.assertTrue(frappe.db.exists("Bank Account", {"bank_account_no": CREATED_ACCOUNT, "party": employee}))
		started.assert_called_once()
		_file, stored = bank_report._load_batch("ToDo", todo.name)
		self.assertEqual(stored["rows"][0]["status"], "created")

	def test_unknown_bank_is_refused(self):
		todo = make_todo()
		with self.assertRaises(frappe.ValidationError):
			bank_report.create_accounts("ToDo", todo.name, "No Such Bank")

	def test_create_before_reading_is_refused(self):
		todo = make_todo()
		bank = frappe.db.get_value("Bank", {}, "name")
		with self.assertRaises(frappe.ValidationError):
			bank_report.create_accounts("ToDo", todo.name, bank)

	def test_read_without_a_pdf_is_refused(self):
		todo = make_todo()
		with self.assertRaises(frappe.ValidationError):
			bank_report.read_report("ToDo", todo.name)

	def test_page_with_a_missing_row_is_refused(self):
		reply = json.dumps({"rows": [{"id_number": CIVIL_ID, "account_number": ACCOUNT}], "total_records": 2})
		image = SimpleNamespace(name="page.jpg", data=b"x")
		adapter = SimpleNamespace(complete=lambda **kwargs: None)
		with patch.object(bank_report, "run_sync", return_value=SimpleNamespace(text=reply)):
			with self.assertRaises(frappe.ValidationError):
				bank_report._read_page(adapter, image)
