"""Docu's show-when and flag edits: aim at the section, apply, read the form back, and say the result in plain words."""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, sbool

from processa.api.docu import apply_field_properties

AIMED_AT_SECTIONS = ("depends_on", "hidden")
TEXT_PROPERTIES = ("depends_on", "label")
PROPERTY_WORDS = {
	"depends_on": "show-when condition",
	"label": "label",
	"hidden": "hidden setting",
	"reqd": "mandatory setting",
	"read_only": "read-only setting",
}
_CONDITION = re.compile(r"^eval:(!?)doc\.(\w+)(?:==(['\"])(.*)\3)?$")


def apply_confirmed_properties(doctype: str, changes: list) -> list:
	"""Apply the changes, read the form back to confirm each, and return one plain line per change."""
	changes = [_aim_at_section(frappe.get_meta(doctype), change) for change in changes]
	lines = apply_field_properties(doctype, changes)
	proposed = bool(frappe.flags.get("a2a_propose_only"))
	meta = frappe.get_meta(doctype)
	if not proposed:
		_confirm(meta, changes)
	return [_plain_line(meta, change, line, proposed) for change, line in zip(changes, lines)]


def _aim_at_section(meta, change: dict) -> dict:
	"""A show-when or hidden change on a field that shares its label with a section goes to the section row."""
	field = meta.get_field(change.get("fieldname"))
	label = (field.label or "").strip().lower() if field else ""
	if not label or field.fieldtype == "Section Break" or change.get("property") not in AIMED_AT_SECTIONS:
		return change
	sections = [f for f in meta.fields if f.fieldtype == "Section Break" and (f.label or "").strip().lower() == label]
	if len(sections) > 1:
		frappe.throw(_("More than one section is called {0}. Which one do you mean?").format(field.label))
	return {**change, "fieldname": sections[0].fieldname} if sections else change


def _confirm(meta, changes: list) -> None:
	for change in changes:
		field, prop = meta.get_field(change["fieldname"]), change["property"]
		if prop in TEXT_PROPERTIES:
			held = cstr(field.get(prop)).strip() == cstr(change.get("value")).strip()
		else:
			held = cint(field.get(prop)) == int(bool(sbool(change.get("value"))))
		if not held:
			frappe.throw(
				_("The change to {0} did not take effect: after saving, the form still has the old {1}.").format(
					field.label or field.fieldname, _(PROPERTY_WORDS[prop])
				)
			)


def _plain_line(meta, change: dict, line: str, proposed: bool) -> str:
	if change["property"] != "depends_on":
		return line
	sentence = _describe_condition(meta, change["fieldname"], cstr(change.get("value")).strip())
	return _("Proposed, not applied: {0}").format(sentence) if proposed else sentence


def _describe_condition(meta, fieldname: str, condition: str) -> str:
	label = meta.get_field(fieldname).label or fieldname
	if not condition:
		return _("{0} always shows.").format(label)
	found = _CONDITION.match(condition)
	target = meta.get_field(found.group(2)) if found else None
	if not target:
		return _("{0} now shows only when the condition you gave holds.").format(label)
	name = target.label or target.fieldname
	if found.group(4) is not None:
		return _("{0} now shows only when {1} is {2}.").format(label, name, found.group(4))
	state = _("ticked") if target.fieldtype == "Check" else _("filled in")
	if found.group(1):
		return _("{0} is now hidden when {1} is {2}.").format(label, name, state)
	return _("{0} now shows only when {1} is {2}.").format(label, name, state)
