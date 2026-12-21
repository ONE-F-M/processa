# Copyright (c) 2026, one-fm and contributors
"""DocType settings Docu changes on a DocType it customizes rather than edits in place."""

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
