# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu reports a change as applied only when reading the DocType back shows it."""

import frappe
from frappe import _

from processa.ai_agent_registry.definitions.docu.tools import diff_ir, read_doctype_definition
from processa.api.common import parse_json_or_passthrough
from processa.api.docu import can_change_forms

LAYOUT_FIELDTYPES = ("Section Break", "Column Break", "Tab Break")
TABLE_FIELDTYPES = ("Table", "Table MultiSelect")


@frappe.whitelist()
def verify_doctype(ir: str) -> dict:
	"""Read the saved DocType back and report what the requested form has that it lacks."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Please sign in to use Docu."), frappe.PermissionError)
	if not can_change_forms():
		frappe.throw(_("You are not allowed to create or change forms through Docu."), frappe.PermissionError)
	requested = parse_json_or_passthrough(ir)
	if not isinstance(requested, dict) or not frappe.db.exists("DocType", requested.get("doctype_name")):
		frappe.throw(_("There is no saved form to check."), frappe.DoesNotExistError)
	unapplied = unapplied_changes(requested["doctype_name"], requested)
	return {"verified": not unapplied, "unapplied": unapplied}


def unapplied_changes(name: str, requested: dict) -> list[str]:
	"""Requested fields, types, options and required flags that are missing when the saved DocType is read back."""
	frappe.clear_cache(doctype=name)
	saved = read_doctype_definition(name) or {}
	saved_labels = {str(f.get("label") or "").strip().lower() for f in saved.get("fields") or []}
	diff = diff_ir(saved, requested)
	unapplied = [
		_("Field {0} was not added.").format(f.get("label") or f.get("fieldname"))
		for f in diff["added"]
		if f.get("fieldtype") not in LAYOUT_FIELDTYPES
		and str(f.get("label") or "").strip().lower() not in saved_labels
	]
	requested_types = {f.get("fieldname"): f.get("fieldtype") for f in requested.get("fields") or []}
	for change in diff["changed"]:
		for attr, values in change["changes"].items():
			if attr not in ("fieldtype", "options", "reqd"):
				continue
			if attr == "options" and requested_types.get(change["fieldname"]) in TABLE_FIELDTYPES:
				continue
			unapplied.append(
				_("Field {0} still has {1} {2}, not {3}.").format(
					change["fieldname"], attr, values["from"] or _("empty"), values["to"] or _("empty")
				)
			)
	return unapplied
