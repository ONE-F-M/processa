# Copyright (c) 2026, one-fm and contributors
"""Read the rows of a scanned bank report attached to a document."""

import base64
import io
import json
import re
from types import SimpleNamespace

import frappe
import pypdf
from frappe import _

from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import (
	get_agent_config,
)
from processa.processa_engine.agent_runtime.llm_factory import get_llm_adapter_from_settings
from processa.processa_engine.agent_runtime.turn_state import run_sync

AGENT_KEY = "ai_onboarding_officer"
REPORT_FILE_ENDINGS = (".pdf", ".png", ".jpg", ".jpeg")
READ_SYSTEM = "You read a scanned bank report. Reply with JSON only."
READ_PROMPT = (
	'Return a JSON object {"rows": [{"id_number": "", "name": "", "customer_no": "", "account_number": ""}], '
	'"total_records": 0}. One row per customer line on this page. Copy digits exactly. '
	"total_records is the number printed after TOTAL NO OF RECORDS IN THE FILE."
)


def pdf_rows(doctype: str, name: str) -> dict:
	"""The rows read from the newest PDF or image attached to the document, and that File name."""
	file = _newest_report(doctype, name)
	adapter = get_llm_adapter_from_settings(get_agent_config(AGENT_KEY))
	pages = [SimpleNamespace(name=file.file_name, data=file.get_content())]
	if file.file_name.lower().endswith(".pdf"):
		reader = pypdf.PdfReader(io.BytesIO(file.get_content()))
		pages = [image for page in reader.pages for image in page.images]
	rows, unverified = [], False
	for page in pages:
		data = _read_page(adapter, page)
		rows += data["rows"]
		unverified = unverified or not data["total_records"]
	return {"file": file.name, "rows": rows, "unverified": unverified}


def _newest_report(doctype: str, name: str):
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": name},
		or_filters=[["file_name", "like", "%" + ending] for ending in REPORT_FILE_ENDINGS],
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if not files:
		frappe.throw(_("No PDF or image is attached to {0} {1}.").format(doctype, name))
	return frappe.get_doc("File", files[0])


def _read_page(adapter, image) -> dict:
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
	if data["total_records"] and len(data["rows"]) != data["total_records"]:
		message = _("Read {0} rows on a page that prints {1}.")
		frappe.throw(message.format(len(data["rows"]), data["total_records"]))
	return data
