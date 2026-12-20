# Copyright (c) 2026, one-fm and contributors
"""Read a scanned bank report attached to a document and create Bank Accounts from its rows."""

import base64
import io
import json
import re

import frappe
import pypdf
from frappe import _
from frappe.utils import cstr

from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import (
	get_agent_config,
)
from processa.processa_engine.agent_runtime.llm_factory import get_llm_adapter_from_settings
from processa.processa_engine.agent_runtime.turn_state import run_sync

AGENT_KEY = "ai_onboarding_officer"
BATCH_FILE = "bank_batch.json"
CIVIL_ID_LENGTH = 12
APPROVAL_MESSAGE = "BankAccountBatch_Created"
READ_SYSTEM = "You read a scanned bank report. Reply with JSON only."
READ_PROMPT = (
	'Return a JSON object {"rows": [{"id_number": "", "name": "", "customer_no": "", "account_number": ""}], '
	'"total_records": 0}. One row per customer line on this page. Copy digits exactly. '
	"total_records is the number printed after TOTAL NO OF RECORDS IN THE FILE."
)


def read_report(doctype: str, name: str) -> dict:
	"""Read the newest PDF attached to the document, match its rows to employees and store the batch."""
	file = _newest_pdf(doctype, name)
	rows = _pdf_rows(file)
	seen = set()
	for row in rows:
		row.update(_check_row(row, seen))
	batch = {"file": file.name, "rows": rows}
	_save_batch(doctype, name, batch)
	return _summary(batch)


def create_accounts(doctype: str, name: str, bank: str) -> dict:
	"""Create a Bank Account for each ready row of the stored batch, then start the two confirmations."""
	if not frappe.db.exists("Bank", bank):
		frappe.throw(_("Bank {0} does not exist.").format(bank))
	batch_file, batch = _load_batch(doctype, name)
	created = []
	for row in batch["rows"]:
		if row["status"] != "ready":
			continue
		account = frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": frappe.db.get_value("Employee", row["employee"], "employee_name"),
				"bank": bank,
				"bank_account_no": row["account_number"],
				"party_type": "Employee",
				"party": row["employee"],
			}
		).insert()
		row.update(status="created", bank_account=account.name)
		created.append(account.name)
	batch_file.delete()
	_save_batch(doctype, name, batch)
	if created:
		_start_confirmations(doctype, name, created)
	return {"created": len(created), **_summary(batch)}


def _newest_pdf(doctype: str, name: str):
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": name, "file_name": ["like", "%.pdf"]},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if not files:
		frappe.throw(_("No PDF is attached to {0} {1}.").format(doctype, name))
	return frappe.get_doc("File", files[0])


def _pdf_rows(file) -> list:
	adapter = get_llm_adapter_from_settings(get_agent_config(AGENT_KEY))
	rows = []
	for page in pypdf.PdfReader(io.BytesIO(file.get_content())).pages:
		for image in page.images:
			rows += _read_page(adapter, image)
	return rows


def _read_page(adapter, image) -> list:
	media_type = "image/png" if image.name.lower().endswith(".png") else "image/jpeg"
	reply = run_sync(
		adapter.complete(
			system=READ_SYSTEM,
			user=READ_PROMPT,
			images=[{"media_type": media_type, "data": base64.b64encode(image.data).decode()}],
			max_tokens=4000,
		)
	).text
	data = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
	if len(data["rows"]) != data["total_records"]:
		message = _("Read {0} rows on a page that prints {1}.")
		frappe.throw(message.format(len(data["rows"]), data["total_records"]))
	return data["rows"]


def _check_row(row: dict, seen: set) -> dict:
	civil_id, account = cstr(row.get("id_number")), cstr(row.get("account_number"))
	if len(civil_id) != CIVIL_ID_LENGTH or not civil_id.isdigit() or not account.isdigit():
		return {"status": "unreadable", "employee": ""}
	if account in seen or frappe.db.exists("Bank Account", {"bank_account_no": account}):
		return {"status": "account_exists", "employee": ""}
	seen.add(account)
	employees = frappe.get_all(
		"Employee", filters={"one_fm_civil_id": civil_id, "status": ["!=", "Left"]}, pluck="name", limit=2
	)
	if len(employees) != 1:
		return {"status": "no_employee" if not employees else "several_employees", "employee": ""}
	return {"status": "ready", "employee": employees[0]}


def _save_batch(doctype: str, name: str, batch: dict) -> None:
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": BATCH_FILE,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"is_private": 1,
			"content": json.dumps(batch),
		}
	).insert()


def _load_batch(doctype: str, name: str) -> tuple:
	files = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"file_name": ["like", "bank_batch%.json"],
		},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if not files:
		frappe.throw(_("Read the bank file of {0} {1} first.").format(doctype, name))
	file = frappe.get_doc("File", files[0])
	return file, json.loads(file.get_content())


def _summary(batch: dict) -> dict:
	"""Counts and masked rows only, so the model never sees full civil IDs or account numbers."""
	counts = {}
	rows = []
	for number, row in enumerate(batch["rows"], 1):
		counts[row["status"]] = counts.get(row["status"], 0) + 1
		rows.append(
			{
				"row": number,
				"name": row["name"],
				"account_last4": cstr(row["account_number"])[-4:],
				"status": row["status"],
				"employee": row["employee"],
			}
		)
	return {"counts": counts, "rows": rows}


def _start_confirmations(doctype: str, name: str, accounts: list) -> None:
	from processa.processa_engine.instances.starting import trigger_process_by_message

	comment = _("Bank Accounts created: {0}").format(", ".join(accounts))
	frappe.get_doc(doctype, name).add_comment("Info", comment)
	trigger_process_by_message(APPROVAL_MESSAGE, frappe.as_json({"accounts": accounts}), doctype, name)
