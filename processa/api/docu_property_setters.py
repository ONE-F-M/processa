# Copyright (c) 2026, one-fm and contributors
"""Property Setters Docu writes on a DocType it customizes rather than edits in place."""

import frappe
from frappe import _
from frappe.utils import cint, cstr


def apply_standard_doctype_settings(doctype: str, settings: dict) -> tuple[list, list]:
	"""Write each setting that differs from the live meta as a DocType Property Setter.

	Returns the settings written and a note for those Customize Form cannot change.
	"""
	from frappe.custom.doctype.customize_form.customize_form import doctype_properties
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	meta = frappe.get_meta(doctype)
	written, refused = [], []
	for key, value in settings.items():
		current = meta.get(key)
		if isinstance(value, bool | int):
			unchanged = cint(value) == cint(current)
		else:
			unchanged = cstr(value).strip() == cstr(current).strip()
		if unchanged:
			continue
		if key not in doctype_properties:
			refused.append(key)
			continue
		make_property_setter(doctype, None, key, value, doctype_properties[key], for_doctype=True)
		written.append(key)
	if not refused:
		return written, []
	return written, [
		_("{0} cannot be changed on {1} through Customize Form, so it was not applied.").format(
			", ".join(refused), doctype
		)
	]


def search_index_change(meta, fieldname: str, field: dict):
	"""The wanted search_index (0 or 1) when the IR's value differs from the live field, else None."""
	if "search_index" not in field:
		return None
	want = cint(field["search_index"])
	return want if want != cint(meta.get_field(fieldname).get("search_index")) else None


def apply_search_index(name: str, index_changes: dict) -> None:
	"""Save each index change as a Property Setter, then build or drop the database index."""
	if not index_changes:
		return
	for fieldname, want in index_changes.items():
		force_property_setter(name, fieldname, "search_index", want, "Check")
	frappe.clear_cache(doctype=name)
	frappe.db.updatedb(name)


def force_refused_property_changes(doctype: str, desired: dict, docfield_properties: dict) -> None:
	"""Write Property Setters directly for edits Customize Form refused to persist."""
	if not desired:
		return
	frappe.clear_cache(doctype=doctype)
	meta = frappe.get_meta(doctype)
	for (fieldname, prop), val in desired.items():
		df = meta.get_field(fieldname)
		if not df:
			continue
		if norm_prop(prop, df.get(prop), docfield_properties) == norm_prop(prop, val, docfield_properties):
			continue  # already applied (allowed change, or a custom field)
		force_property_setter(doctype, fieldname, prop, val, docfield_properties.get(prop) or "Data")


def norm_prop(prop: str, value, prop_types: dict):
	"""Normalise a DocField property value for change detection.

	Coerces per the property's type so the IR's blanks (``""`` / ``0`` / ``None``)
	compare equal to the live meta values and don't register as edits.
	"""
	t = prop_types.get(prop)
	if t == "Check":
		return 1 if value else 0
	if t == "Int":
		try:
			return int(value or 0)
		except (TypeError, ValueError):
			return 0
	return "" if value in (None, "") else value


def force_property_setter(doctype: str, fieldname: str, prop: str, value, property_type: str) -> None:
	"""Upsert a Property Setter, bypassing Customize Form's soft guards."""
	if property_type == "Check":
		ps_value = "1" if value else "0"
	else:
		ps_value = "" if value is None else str(value)

	ps_name = f"{doctype}-{fieldname}-{prop}"
	if frappe.db.exists("Property Setter", ps_name):
		ps = frappe.get_doc("Property Setter", ps_name)
		ps.value = ps_value
		ps.property_type = property_type
		ps.flags.ignore_permissions = True  # callers check write permission on the DocType first
		ps.save(ignore_permissions=True)  # callers check write permission on the DocType first
	else:
		frappe.make_property_setter(
			{
				"doctype": doctype,
				"doctype_or_field": "DocField",
				"fieldname": fieldname,
				"property": prop,
				"value": ps_value,
				"property_type": property_type,
			},
			is_system_generated=False,
		)
