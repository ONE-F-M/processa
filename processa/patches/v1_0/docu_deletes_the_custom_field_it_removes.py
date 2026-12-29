"""Docu's field editor deletes the Custom Field behind a removed field and reports only what the saved form holds."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

STATE_OLD = '    _lines = []\n    reply = ""\n'
STATE_NEW = STATE_OLD + "    _removed = []\n    _retyped = []\n    _unsaved = []\n"

REMOVE_OLD = '                _lines.append(frappe._("Removed {0}").format(_labels[_fn]))\n'
REMOVE_NEW = "                _removed.append((_fn, _labels[_fn]))\n"

# A delegated turn only proposes, so nothing may be deleted or reported as saved.
STATUS_OLD = (
	'                if _res.get("status") in ("pending_approval", "needs_listing_decision", "needs_placement"):\n'
	'                    reply = _res.get("message") or ""\n'
)
STATUS_NEW = (
	'                if _res.get("status") != "applied":\n'
	'                    reply = _res.get("message") or frappe._("Proposed, not applied: nothing on {0} has changed.").format(doctype)\n'
)

RETYPE_OLD = '                        _lines.append(frappe._("Changed {0} from {1} to {2}").format(_labels[_fn], _f.get("fieldtype"), _op.get("fieldtype") or ""))\n'
RETYPE_NEW = '                        _retyped.append((_fn, _op.get("fieldtype"), frappe._("Changed {0} from {1} to {2}").format(_labels[_fn], _f.get("fieldtype"), _op.get("fieldtype") or "")))\n'

VERIFY = """                    for _fieldname, _label in _removed:
                        _custom = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": _fieldname})
                        if _custom:
                            frappe.delete_doc("Custom Field", _custom)
                        if frappe.get_meta(doctype, cached=False).get_field(_fieldname):
                            _unsaved.append(frappe._("I could not remove {0}: it is part of the standard form. I can hide it instead.").format(_label))
                        else:
                            _lines.append(frappe._("Removed {0}").format(_label))
                    _meta = frappe.get_meta(doctype, cached=False)
                    for _fieldname, _type, _done in _retyped:
                        if _type and _meta.get_field(_fieldname).fieldtype != _type:
                            _unsaved.append(frappe._("The type of {0} was not changed.").format(_meta.get_field(_fieldname).label or _fieldname))
                        else:
                            _lines.append(_done)
"""
SAVED_OLD = "                    _placed = frappe.get_meta(doctype).fields\n"
SAVED_NEW = VERIFY + SAVED_OLD

PLACED_OLD = (
	"                    for _fieldname, _anchor, _unknown, _name in _added:\n"
	"                        _line = _placement.describe_field_placement("
)
PLACED_NEW = (
	"                    for _fieldname, _anchor, _unknown, _name in _added:\n"
	"                        _order = [_d.fieldname for _d in _placed]\n"
	"                        if _fieldname not in _order:\n"
	'                            _unsaved.append(frappe._("{0} was not added.").format(_name))\n'
	"                            continue\n"
	"                        if _anchor and _order[_order.index(_fieldname) - 1] != _anchor:\n"
	'                            _unsaved.append(frappe._("{0} was added, but not in the place you asked.").format(_name))\n'
	"                        _line = _placement.describe_field_placement("
)

REPLY_OLD = (
	"    if _lines and not reply:\n"
	'        reply = frappe._("Done. On {0}:").format(doctype) + "\\n- " + "\\n- ".join(_lines)\n'
)
REPLY = """    if _lines and not reply:
        _head = frappe._("On {0}, only part of this was saved:") if _unsaved else frappe._("Done. On {0}:")
        reply = _head.format(doctype) + "\\n- " + "\\n- ".join(_lines)
    if _unsaved:
        reply = "\\n".join(([reply] if reply else []) + _unsaved)
"""

SCRIPT_EDITS = (
	(STATE_OLD, STATE_NEW),
	(REMOVE_OLD, REMOVE_NEW),
	(STATUS_OLD, STATUS_NEW),
	(RETYPE_OLD, RETYPE_NEW),
	(SAVED_OLD, SAVED_NEW),
	(PLACED_OLD, PLACED_NEW),
	(REPLY_OLD, REPLY),
)


def execute():
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		apply_edits("Server Script", name, "script", SCRIPT_EDITS, "only part of this was saved")
