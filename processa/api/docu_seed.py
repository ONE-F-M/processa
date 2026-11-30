# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Seed records for Docu: the checks, the preview counts and the apply-time creation.

hooks.py routes processa.api.docu.preview_doctype, apply_doctype and approve_doctype_change here. Each call
runs the Docu function first, so its gates and permission checks decide before any record is created.
"""

import frappe
from frappe import _
from frappe.utils import strip_html

from processa.ai_agent_security.identity import user_for
from processa.api import docu
from processa.api.common import parse_json_or_passthrough
from processa.utils.session import as_user

MAX_SEED_RECORDS = 200
NOT_VALUES = ("Section Break", "Column Break", "Tab Break", "HTML", "Heading", "Table", "Table MultiSelect")


def seed_key_field(ir: dict) -> str | None:
	"""The field seed records are matched on: the autoname field, or name when the DocType prompts for one."""
	name = (ir.get("doctype_name") or "").strip()
	autoname = (ir.get("autoname") or "").strip()
	if not autoname and frappe.db.exists("DocType", name):
		autoname = frappe.db.get_value("DocType", name, "autoname") or ""
	if autoname.startswith("field:"):
		return autoname[len("field:"):]
	return "name" if autoname.lower() == "prompt" else None


def seed_violations(ir: dict) -> list:
	"""Check each seed record against the DocType's own fields; every message names the record."""
	records = ir.get("seed_records")
	if records is None:
		return []
	if not isinstance(records, list):
		return ["'seed_records' must be a list."]
	if not records:
		return []
	if len(records) > MAX_SEED_RECORDS:
		return [f"Too many seed records ({len(records)}); maximum is {MAX_SEED_RECORDS}."]
	key = seed_key_field(ir)
	if not key:
		return ["Seed records need the DocType to be named by a field ('field:fieldname') or to prompt for a name."]
	fields = {
		f["fieldname"].strip(): f
		for f in ir.get("fields") or []
		if isinstance(f, dict) and (f.get("fieldname") or "").strip() and f.get("fieldtype") not in NOT_VALUES
	}
	if key != "name" and key not in fields:
		return [f"Seed records are matched on '{key}', which is not a field of this DocType."]
	out, keys, uniques = [], set(), {}
	for pos, rec in enumerate(records, 1):
		if not isinstance(rec, dict):
			out.append(f"Seed record #{pos} is not an object.")
			continue
		value = str(rec.get(key) if rec.get(key) is not None else "").strip()
		label = f'Seed record "{value}"' if value else f"Seed record #{pos}"
		if not value:
			out.append(f"{label} has no '{key}'.")
		elif value in keys:
			out.append(f"{label} is listed twice.")
		keys.add(value)
		for fieldname, field in fields.items():
			given = rec.get(fieldname)
			if given in (None, ""):
				if field.get("reqd") and not field.get("default"):
					out.append(f"{label} is missing the required field '{fieldname}'.")
				continue
			if field.get("unique") and uniques.setdefault((fieldname, str(given)), label) != label:
				out.append(f"{label} repeats {fieldname} '{given}' of {uniques[(fieldname, str(given))]}.")
			choices = [c.strip() for c in (field.get("options") or "").split("\n") if c.strip()]
			if field.get("fieldtype") == "Select" and choices and str(given) not in choices:
				out.append(f"{label}: '{given}' is not an option of '{fieldname}'.")
		out.extend(
			f"{label} has '{fn}', which is not a field of this DocType." for fn in rec if fn != "name" and fn not in fields
		)
	return out


def existing_seed_keys(ir: dict) -> set:
	"""The key values from the seed records that already exist as records of the DocType."""
	name = ir["doctype_name"].strip()
	if not frappe.db.exists("DocType", name):
		return set()
	key = seed_key_field(ir)
	values = [str(r[key]).strip() for r in ir["seed_records"]]
	return {str(v) for v in frappe.get_all(name, filters={key: ["in", values]}, pluck=key)}


def seed_records(ir: dict) -> int:
	"""Insert the seed records not there yet and return how many were added; existing records are never touched."""
	records = ir.get("seed_records") or []
	if not records:
		return 0
	name, key = ir["doctype_name"].strip(), seed_key_field(ir)
	present = existing_seed_keys(ir)
	added = 0
	with as_user(user_for(docu.DOCU_AGENT) or "Administrator"):
		for record in records:
			value = str(record[key]).strip()
			if value in present:
				continue
			try:
				frappe.get_doc({"doctype": name, **record}).insert(ignore_permissions=True)  # the Docu call passed its gates
			except (frappe.ValidationError, frappe.DuplicateEntryError) as e:
				frappe.throw(_('Seed record "{0}" was not created: {1}').format(value, strip_html(str(e))))
			added += 1
	return added


def _refuse_bad_seeds(ir) -> None:
	problems = seed_violations(ir) if isinstance(ir, dict) else []
	if problems:
		frappe.throw(_("The seed records have problems that must be fixed first:<br>") + "<br>".join(problems))


@frappe.whitelist()
def preview_doctype(ir: str) -> dict:
	"""The Docu preview, with the seed records checked and counted."""
	out = docu.preview_doctype(ir)
	ir_dict = parse_json_or_passthrough(ir)
	if not out.get("valid") or not isinstance(ir_dict, dict) or not ir_dict.get("seed_records"):
		return out
	problems = seed_violations(ir_dict)
	if problems:
		return {"valid": False, "violations": problems}
	present = existing_seed_keys(ir_dict)
	total = len(ir_dict["seed_records"])
	out.update(seed_total=total, seed_new=total - len(present), seed_existing=len(present))
	out["summary"] += " " + _("{0} seed record(s): {1} new, {2} already there.").format(
		total, out["seed_new"], out["seed_existing"])
	return out


@frappe.whitelist()
def apply_doctype(ir: str, confirm: int = 0, process: str | None = None, list_in_process: str | int | None = None,
                  base_modified: str | None = None) -> dict:
	"""Apply a Docu IR, then create the seed records that are not there yet."""
	ir_dict = parse_json_or_passthrough(ir)
	_refuse_bad_seeds(ir_dict)
	result = docu.apply_doctype(ir, confirm, process, list_in_process, base_modified)
	if result.get("status") == "applied":
		result["seeded"] = seed_records(ir_dict)
	return result


@frappe.whitelist()
def approve_doctype_change(request: str, confirm: int = 0) -> dict:
	"""Approve a pending change, then create the seed records of the approved IR."""
	ir_dict = parse_json_or_passthrough(frappe.db.get_value("Doctype Change Request", request, "requested_ir"))
	_refuse_bad_seeds(ir_dict)
	result = docu.approve_doctype_change(request, confirm)
	if result.get("status") == "applied":
		result["seeded"] = seed_records(ir_dict)
	return result
