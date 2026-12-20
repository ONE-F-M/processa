import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.utils import bank_report


def make_todo():
	todo = {"doctype": "ToDo", "allocated_to": "Administrator", "description": "bank report"}
	return frappe.get_doc(todo).insert()


def page_reply(rows, total):
	return SimpleNamespace(text=json.dumps({"rows": rows, "total_records": total}))


class TestBankReport(FrappeTestCase):
	def test_read_without_a_pdf_is_refused(self):
		todo = make_todo()
		with self.assertRaises(frappe.ValidationError):
			bank_report.pdf_rows("ToDo", todo.name)

	def test_page_with_a_missing_row_is_refused(self):
		image = SimpleNamespace(name="page.jpg", data=b"x")
		adapter = SimpleNamespace(complete=lambda **kwargs: None)
		reply = page_reply([{"id_number": "1", "account_number": "2"}], 2)
		with patch.object(bank_report, "run_sync", return_value=reply):
			with self.assertRaises(frappe.ValidationError):
				bank_report._read_page(adapter, image)

	def test_page_rows_are_returned_when_the_count_matches(self):
		image = SimpleNamespace(name="page.jpg", data=b"x")
		adapter = SimpleNamespace(complete=lambda **kwargs: None)
		rows = [{"id_number": "1", "account_number": "2"}]
		with patch.object(bank_report, "run_sync", return_value=page_reply(rows, 1)):
			self.assertEqual(bank_report._read_page(adapter, image), rows)
