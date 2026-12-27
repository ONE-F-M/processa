"""Docu's field editor deletes the Custom Field behind a removed field and says Removed only once it is gone."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

STATE_OLD = '    _lines = []\n    reply = ""\n'
STATE_NEW = STATE_OLD + "    _removed = []\n    _unsaved = []\n"

REMOVE_OLD = '                _lines.append(frappe._("Removed {0}").format(_labels[_fn]))\n'
REMOVE_NEW = "                _removed.append((_fn, _labels[_fn]))\n"

VERIFY = """                    for _fieldname, _label in _removed:
                        _custom = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": _fieldname})
                        if _custom:
                            frappe.delete_doc("Custom Field", _custom)
                        if frappe.get_meta(doctype, cached=False).get_field(_fieldname):
                            _unsaved.append(frappe._("I could not remove {0}: it is part of the standard form. I can hide it instead.").format(_label))
                        else:
                            _lines.append(frappe._("Removed {0}").format(_label))
"""
SAVED_OLD = "                    _placed = frappe.get_meta(doctype).fields\n"
SAVED_NEW = VERIFY + SAVED_OLD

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

SCRIPT_EDITS = ((STATE_OLD, STATE_NEW), (REMOVE_OLD, REMOVE_NEW), (SAVED_OLD, SAVED_NEW), (REPLY_OLD, REPLY))


def execute():
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		apply_edits("Server Script", name, "script", SCRIPT_EDITS, "only part of this was saved")
