# Copyright (c) 2026, one-fm and contributors
"""Where a field Docu adds sits on the form, and the sentence that says so.

The anchor of each new field is the previous field of the definition that is already on the form (a section
break counts), so a field first in a section lands after that section's own break. The sentence is computed
from the field order, never written by the model. Nothing here imports processa.api.docu: the caller passes
the field lists in.
"""

import frappe
from frappe import _

from processa.ai_agent_registry.definitions.docu.validators import RESERVED_FIELDNAMES

LAYOUT_TYPES = ("Section Break", "Column Break", "Tab Break")
SECTION_TYPES = ("Section Break", "Tab Break")


def creates(fields: list, live) -> set:
	"""Fieldnames of the definition's real fields that the DocType does not have yet."""
	have = {d.fieldname for d in live if d.fieldname}
	out = set()
	for f in fields:
		if not isinstance(f, dict) or f.get("fieldtype") in LAYOUT_TYPES:
			continue
		fn = (f.get("fieldname") or "").strip()
		if fn and fn not in RESERVED_FIELDNAMES and fn not in have:
			out.add(fn)
	return out


def new_field_anchors(fields: list, live, new: set) -> dict:
	"""``{new fieldname: insert_after}`` in definition order; None when nothing precedes the field."""
	live_names = {d.fieldname for d in live if d.fieldname}
	anchors: dict = {}
	prev = None
	for f in fields:
		fn = f.get("fieldname") or ""
		if fn in live_names:
			prev = fn
		elif fn in new:
			anchors[fn] = prev
			prev = fn
	return anchors


def set_insert_after(new_fields: list, anchors: dict, live) -> None:
	"""Set insert_after on each Custom Field payload; with no previous field it goes after the first live field."""
	first = next((d.fieldname for d in live if d.fieldname), None)
	for payload in new_fields:
		after = anchors.get(payload.get("fieldname")) or first
		if after:
			payload["insert_after"] = after


def place_new_fields(new_fields: list, fields: list, live) -> None:
	"""Anchor every new Custom Field payload to the field before it in the definition."""
	set_insert_after(
		new_fields, new_field_anchors(fields, live, {p.get("fieldname") for p in new_fields}), live
	)


def simulate_order(live, fields: list, anchors: dict) -> list:
	"""The form's rows as ``{fieldname, fieldtype, label}`` once the new fields sit after their anchors."""
	rows = [
		{"fieldname": d.fieldname or "", "fieldtype": d.fieldtype or "", "label": d.label or ""} for d in live
	]
	first = rows[0]["fieldname"] if rows else None
	by_name = {f.get("fieldname"): f for f in fields}
	for fn, anchor in anchors.items():
		f = by_name.get(fn) or {}
		row = {"fieldname": fn, "fieldtype": f.get("fieldtype") or "Data", "label": f.get("label") or ""}
		at = next((i for i, r in enumerate(rows) if r["fieldname"] == (anchor or first)), -1)
		rows.insert(at + 1, row)
	return rows


def describe_field_placement(rows: list, fieldname: str) -> str:
	"""Say where a field sits: its section by label, the field before it and the field after it.

	Column breaks are not neighbours; a section or tab break ends the section.
	"""
	order = [(r.get("fieldname") or "", r.get("fieldtype") or "", r.get("label") or "") for r in rows]
	at = next((i for i, r in enumerate(order) if r[0] == fieldname), None)
	if at is None:
		return ""
	label = order[at][2] or fieldname
	prev = nxt = None
	section = _("the top section")
	for name, ftype, flabel in reversed(order[:at]):
		if ftype in SECTION_TYPES:
			section = _("the {0} section").format(flabel) if flabel else _("an unlabelled section")
			break
		if prev is None and ftype not in LAYOUT_TYPES:
			prev = flabel or name
	for name, ftype, flabel in order[at + 1 :]:
		if ftype in SECTION_TYPES:
			break
		if ftype not in LAYOUT_TYPES:
			nxt = flabel or name
			break
	if prev and nxt:
		return _("Added {0} in {1}, after {2} and before {3}.").format(label, section, prev, nxt)
	if nxt:
		return _("Added {0} first in {1}, before {2}.").format(label, section, nxt)
	if prev:
		return _("Added {0} last in {1}, after {2}.").format(label, section, prev)
	return _("Added {0} as the only field in {1}.").format(label, section)


def _shortfall(rows: list, fieldname: str, anchor) -> str:
	"""A sentence saying the field is not where the request put it, or empty when it is."""
	names = [r.get("fieldname") or "" for r in rows]
	at = names.index(fieldname)
	if (names[at - 1] if at else None) == anchor:
		return ""
	if anchor is None:
		return " " + _("I could not put it first on the form, so this is where it went.")
	label = next(((r.get("label") or anchor) for r in rows if r.get("fieldname") == anchor), anchor)
	return " " + _("I could not put it right after {0}, so this is where it went.").format(label)


def placement_lines(rows: list, anchors: dict, in_place: bool) -> list:
	"""One computed sentence per new field; a DocType rebuilt in place keeps the definition order, so it needs no shortfall note."""
	lines = []
	for fieldname, anchor in anchors.items():
		text = describe_field_placement(rows, fieldname)
		if text:
			lines.append(text if in_place else text + _shortfall(rows, fieldname, anchor))
	return lines


def _seat_before_older_fields(name: str, anchors: dict, older: set, first) -> None:
	"""Make a new field come right after its anchor, ahead of Custom Fields that already hang from that anchor.

	Frappe orders Custom Fields that share an anchor by when they were made, not by where the request put the
	new one, so a field first in a section landed behind earlier additions to it. Pointing the older ones at
	the new field puts it first and keeps them in their own order behind it.
	"""
	moved = False
	for fieldname, anchor in anchors.items():
		for custom_field in frappe.get_all(
			"Custom Field",
			filters={"dt": name, "insert_after": anchor or first, "fieldname": ["in", list(older)]},
			pluck="name",
		):
			frappe.db.set_value(
				"Custom Field", custom_field, "insert_after", fieldname, update_modified=False
			)
			moved = True
	if moved:
		frappe.db.commit()  # the apply has already committed; this keeps the order it just fixed
		frappe.clear_cache(doctype=name)


def applied_placements(name: str, fields: list, live_before, in_place: bool) -> list:
	"""Where each field this change added now sits, read from the form's real field order."""
	try:
		frappe.clear_cache(doctype=name)
		live_after = list(frappe.get_meta(name).fields)
		anchors = new_field_anchors(
			fields, live_before, creates(fields, live_before) & {d.fieldname for d in live_after}
		)
		if not in_place:
			first = next((d.fieldname for d in live_before if d.fieldname), None)
			_seat_before_older_fields(name, anchors, {d.fieldname for d in live_before}, first)
		return placement_lines(list(frappe.get_meta(name).fields), anchors, in_place)
	except Exception:
		frappe.log_error(title=f"Docu placement text failed ({name})", message=frappe.get_traceback())
		return []


def note_preview(out: dict, name: str, fields: list, live, in_place: bool) -> None:
	"""Add to a preview where each new field will sit if the change is applied."""
	try:
		anchors = new_field_anchors(fields, live, creates(fields, live))
		rows = fields if in_place else simulate_order(live, fields, anchors)
		out["placements"] = placement_lines(rows, anchors, in_place) if anchors else []
		if out["placements"]:
			out["summary"] = (out.get("summary") or "") + " " + " ".join(out["placements"])
	except Exception:
		frappe.log_error(title=f"Docu placement preview failed ({name})", message=frappe.get_traceback())
