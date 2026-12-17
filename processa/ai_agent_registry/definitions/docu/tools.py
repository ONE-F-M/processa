"""Docu's tool functions: read, diff and validate DocType definitions in the Docu IR shape.

docu's form builder reads and diffs through the same functions.
"""

import json
import re
from datetime import datetime

import frappe
from frappe import _
from frappe.utils import cint, flt

from processa.ai_agent_registry.definitions.docu.validators import validate_doctype_ir
from processa.ai_agent_registry.definitions.shared.helpers import tool_envelope


@tool_envelope("Docu Tool - list_doctypes", lambda search: json.dumps([]))
def list_doctypes(search: str = "") -> str:
	"""Up to 50 non-child DocTypes (name, module, custom), newest modified first, optionally filtered by *search*."""
	filters = {"istable": 0}
	if search:
		filters["name"] = ["like", f"%{search}%"]
	rows = frappe.get_all(
		"DocType", filters=filters, fields=["name", "module", "custom"],
		order_by="modified desc", limit_page_length=50,
	)
	return json.dumps(rows)


@tool_envelope("Docu Tool - doctype_exists", lambda doctype: json.dumps({"exists": False, "custom": False}))
def doctype_exists(doctype: str) -> str:
	"""Return whether a DocType exists and whether it is a custom DocType."""
	exists = bool(frappe.db.exists("DocType", doctype))
	is_custom = bool(frappe.db.get_value("DocType", doctype, "custom")) if exists else False
	return json.dumps({"exists": exists, "custom": is_custom})


# Field boolean attributes (stored 0/1 in DocField).
DOCFIELD_FLAGS = (
	"reqd", "unique", "in_list_view", "in_standard_filter", "in_global_search",
	"in_preview", "in_filter", "allow_in_quick_entry", "bold", "translatable",
	"fetch_if_empty", "hidden", "read_only", "search_index", "set_only_once",
	"allow_bulk_edit", "ignore_user_permissions", "allow_on_submit", "report_hide",
	"remember_last_selected_value", "ignore_xss_filter", "no_copy", "print_hide",
	"print_hide_if_no_value", "hide_days", "hide_seconds", "non_negative",
	"is_virtual", "sort_options", "show_on_timeline", "make_attachment_public",
	"collapsible",
)
# Field integer attributes.
DOCFIELD_INTS = ("length", "columns", "permlevel")
# Field free-text attributes.
DOCFIELD_STRS = (
	"options", "default", "description", "depends_on", "mandatory_depends_on",
	"read_only_depends_on", "fetch_from", "precision", "print_width", "width",
	"max_height", "documentation_url", "placeholder",
)
# Field attributes Docu carries both ways between the IR and DocField.
DOCFIELD_ATTRS = ("fieldname", "label", "fieldtype") + DOCFIELD_STRS + DOCFIELD_INTS + DOCFIELD_FLAGS

# DocType-level settings Docu can configure, both ways between the IR and DocType.
DOCTYPE_SETTING_FLAGS = (
	"is_submittable", "issingle", "editable_grid", "quick_entry", "track_changes",
	"track_seen", "track_views", "beta", "hide_toolbar", "allow_copy", "allow_rename",
	"allow_import", "allow_events_in_timeline", "allow_auto_repeat", "show_preview_popup",
	"show_name_in_global_search", "show_title_field_in_link", "translated_doctype",
	"make_attachments_public", "is_tree",
)
DOCTYPE_SETTING_INTS = ("max_attachments",)
DOCTYPE_SETTING_STRS = (
	"description", "image_field", "title_field", "search_fields",
	"default_print_format", "sort_field", "sort_order", "document_type",
)

# Every DocPerm right is carried, so writing back a DocType read in never drops one the builder hides.
DOCTYPE_PERMISSION_FLAGS = (
	"select", "read", "write", "create", "delete", "submit", "cancel", "amend",
	"report", "export", "import", "share", "print", "email", "if_owner",
)

DEFAULT_MODULE = "Processa Engine"


def read_doctype_definition(doctype: str) -> dict | None:
	"""An existing DocType in the full Docu IR shape, or None when it does not exist.

	The Docu map, the get_doctype_definition tool and docu's form builder all read through it.
	"""
	if not frappe.db.exists("DocType", doctype):
		return None
	try:
		meta = frappe.get_meta(doctype)
	except Exception:
		return None
	fields = []
	_layout = ("Section Break", "Column Break", "Tab Break")
	for f in meta.fields:
		# A layout break keeps an empty label, so Customize Form writes no label Property Setter for it.
		label = f.label or ("" if f.fieldtype in _layout else f.fieldname)
		row = {"fieldname": f.fieldname, "fieldtype": f.fieldtype, "label": label}
		for attr in DOCFIELD_ATTRS:
			if attr in ("fieldname", "fieldtype", "label"):
				continue
			val = getattr(f, attr, None)
			if attr in DOCFIELD_FLAGS:
				row[attr] = int(bool(val))
			elif attr in DOCFIELD_INTS:
				row[attr] = int(val or 0)
			else:
				row[attr] = val or ""
		fields.append(row)
	out = {
		"doctype_name": doctype,
		"module": getattr(meta, "module", DEFAULT_MODULE),
		"is_child_table": int(bool(getattr(meta, "istable", 0))),
		"custom": int(bool(getattr(meta, "custom", 0))),
		"autoname": getattr(meta, "autoname", "") or "",
		"fields": fields,
	}
	for attr in DOCTYPE_SETTING_FLAGS:
		out[attr] = int(bool(getattr(meta, attr, 0)))
	for attr in DOCTYPE_SETTING_INTS:
		out[attr] = int(getattr(meta, attr, 0) or 0)
	for attr in DOCTYPE_SETTING_STRS:
		out[attr] = getattr(meta, attr, "") or ""
	out["permissions"] = read_doctype_permissions(doctype)
	return out


def compact_ir(ir: dict | None) -> dict | None:
	"""The IR without properties that hold 0 or an empty string, for a prompt the model echoes back.

	Applying an IR reads a missing property as its default, so nothing is lost.
	"""
	if not isinstance(ir, dict):
		return ir

	def _set(row: dict) -> dict:
		return {k: v for k, v in row.items() if v not in (0, "", None)}

	out = _set({k: v for k, v in ir.items() if k not in ("fields", "permissions")})
	out["fields"] = [_set(f) for f in ir.get("fields") or []]
	if "permissions" in ir:
		out["permissions"] = [_set(p) for p in ir["permissions"] or []]
	return out


def read_doctype_permissions(doctype: str) -> list:
	"""The permission rules in force, in IR shape: Custom DocPerm when the DocType has any, else DocPerm."""
	source = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	filters = {"parent": doctype}
	if source == "DocPerm":
		filters["parenttype"] = "DocType"
	rows = []
	for p in frappe.get_all(
		source,
		filters=filters,
		fields=["role", "permlevel", *DOCTYPE_PERMISSION_FLAGS],
		order_by="idx asc",
	):
		row = {"role": p.get("role") or "", "permlevel": int(p.get("permlevel") or 0)}
		for flag in DOCTYPE_PERMISSION_FLAGS:
			row[flag] = int(bool(p.get(flag)))
		rows.append(row)
	return rows


@tool_envelope(
	"Docu Tool - get_doctype_definition",
	lambda doctype: json.dumps({"error": f"Failed to read DocType '{doctype}'."}),
)
def get_doctype_definition(doctype: str) -> str:
	"""Full definition (every field + all its properties + naming) of a DocType, as JSON."""
	ir = read_doctype_definition(doctype)
	if ir is None:
		return json.dumps({"error": f"DocType '{doctype}' does not exist."})
	return json.dumps(ir)


def validate_doctype_json(ir: str = "{}") -> str:
	"""Tool wrapper: parse the IR JSON string and run the schema-safety gate."""
	try:
		data = json.loads(ir) if isinstance(ir, str) else ir
	except (json.JSONDecodeError, TypeError, ValueError) as exc:
		return json.dumps({"valid": False, "violations": [f"Not valid JSON: {exc}"], "fix_hints": []})
	return json.dumps(validate_doctype_ir(data))


def _field_index(ir: dict) -> dict:
	"""Map fieldname to field dict for every IR field that has a fieldname."""
	out = {}
	for f in (ir.get("fields") or []):
		fn = (f.get("fieldname") or "").strip()
		if fn:
			out[fn] = f
	return out


# Field attributes worth surfacing in a diff (label/type/options/flags).
_DIFF_ATTRS = ("label", "fieldtype", "options", "reqd", "unique", "in_list_view", "read_only", "default")


def diff_ir(original: dict, modified: dict) -> dict:
	"""Field-level diff between two DocType IRs: added, removed, changed and a short summary for a chat bubble."""
	orig = _field_index(original or {})
	new = _field_index(modified or {})

	added = [new[fn] for fn in new if fn not in orig]
	removed = [orig[fn] for fn in orig if fn not in new]
	changed = []
	for fn in new:
		if fn not in orig:
			continue
		before, after = orig[fn], new[fn]
		attr_changes = {}
		for attr in _DIFF_ATTRS:
			b, a = before.get(attr), after.get(attr)
			if (b or "") != (a or "") and b != a:
				attr_changes[attr] = {"from": b, "to": a}
		if attr_changes:
			changed.append({"fieldname": fn, "changes": attr_changes})

	lines = []
	for f in added:
		lines.append(f"+ add field '{f.get('label') or f.get('fieldname')}' ({f.get('fieldtype')})")
	for f in removed:
		lines.append(f"- remove field '{f.get('label') or f.get('fieldname')}'")
	for c in changed:
		attrs = ", ".join(f"{k}: {v['from']!r}→{v['to']!r}" for k, v in c["changes"].items())
		lines.append(f"~ change '{c['fieldname']}' ({attrs})")

	return {"added": added, "removed": removed, "changed": changed, "summary": "\n".join(lines)}


TEXT_COLUMNS = ("varchar", "text", "longtext")
TYPED_COLUMNS = ("int", "bigint", "decimal", "date", "datetime", "time")
# Frappe creates these columns as "not null", so an empty value cannot stay empty.
NOT_NULL_FIELDTYPES = ("Check", "Int", "Currency", "Float", "Percent")
INT_LIMITS = {"int": 2**31 - 1, "bigint": 2**63 - 1}
WHOLE_NUMBER = re.compile(r"[+-]?[0-9]+")
DECIMAL_NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)")
DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f")
TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%H:%M:%S.%f")


def fit_stored_values(doctype: str, fields: list) -> None:
	"""For each text field of a custom DocType that becomes a number or date type, refuse stored values
	that cannot convert, then settle the empty ones. Runs before the save, whose column change commits."""
	meta = frappe.get_meta(doctype) if frappe.db.get_value("DocType", doctype, "custom") else None
	if not meta or meta.issingle:
		return
	changes = []
	for field in fields:
		fieldname = (field.get("fieldname") or "").strip()
		current = meta.get_field(fieldname)
		wanted = field.get("fieldtype") or ""
		if (
			current
			and frappe.db.has_column(doctype, fieldname)
			and _column_type(wanted) in TYPED_COLUMNS
			and (frappe.db.get_column_type(doctype, fieldname) or "").lower().startswith(TEXT_COLUMNS)
		):
			changes.append((current, field))
	for current, field in changes:
		_refuse_misfits(doctype, current, field["fieldtype"])
	for current, field in changes:
		_settle_empty_values(doctype, current.fieldname, field)


def _column_type(fieldtype: str) -> str:
	return (frappe.db.type_map.get(fieldtype) or ("",))[0]


def _refuse_misfits(doctype: str, current, wanted: str) -> None:
	"""Throw, naming up to five records, when a stored value cannot live in the field's new type."""
	fieldname = current.fieldname
	stored = frappe.get_all(doctype, filters={fieldname: ["is", "set"]}, pluck=fieldname, distinct=True)
	misfits = [value for value in stored if not _value_fits(value, wanted)]
	if not misfits:
		return
	holding = {fieldname: ["in", misfits]}
	count = frappe.db.count(doctype, holding)
	names = []
	if frappe.has_permission(doctype, "read"):
		names = frappe.get_list(doctype, filters=holding, pluck="name", order_by="name asc", limit=5)
	shown = ", ".join(names)
	if names and count > len(names):
		shown += ", " + _("and {0} more").format(count - len(names))
	if current.fieldtype == wanted:
		frappe.throw(
			_(
				"{0} ({1}) was set to {2}, but {3} record(s) still hold a value a {2} field cannot store, so the change never finished. {4}"
				"Correct or clear the value in those records, then ask again."
			).format(
				current.label or fieldname,
				fieldname,
				wanted,
				count,
				_("They are: {0}.").format(shown) + " " if names else "",
			),
			title=_("Field type cannot change"),
		)
	frappe.throw(
		_(
			"{0} ({1}) is a {2} field and cannot become {3}: {4} record(s) hold a value a {3} field cannot store. {5}"
			"Correct or clear the value in those records first, or add a new {3} field and keep the old one."
		).format(
			current.label or fieldname,
			fieldname,
			current.fieldtype,
			wanted,
			count,
			_("They are: {0}.").format(shown) + " " if names else "",
		),
		title=_("Field type cannot change"),
	)


def _value_fits(value: str, fieldtype: str) -> bool:
	"""True when MariaDB converts the stored text to the field type's column; stricter than MariaDB where unsure."""
	text = value.strip(" ")
	column, size = frappe.db.type_map[fieldtype]
	if column in INT_LIMITS:
		if not WHOLE_NUMBER.fullmatch(text):
			return False
		return int(text) in (0, 1) if fieldtype == "Check" else abs(int(text)) <= INT_LIMITS[column]
	if column == "decimal":
		digits, places = size.split(",")
		return bool(DECIMAL_NUMBER.fullmatch(text)) and abs(float(text)) < 10 ** (int(digits) - int(places))
	return any(_parses(text, fmt) for fmt in (TIME_FORMATS if column == "time" else DATE_FORMATS))


def _parses(text: str, fmt: str) -> bool:
	try:
		datetime.strptime(text, fmt)
	except ValueError:
		return False
	return True


def _settle_empty_values(doctype: str, fieldname: str, field: dict) -> None:
	"""Empty values take the field's default, 0 without one, where the new column cannot be empty; else NULL."""
	if field["fieldtype"] not in NOT_NULL_FIELDTYPES:
		frappe.db.set_value(doctype, {fieldname: ""}, fieldname, None, update_modified=False)
		return
	to_number = cint if _column_type(field["fieldtype"]) == "int" else flt
	fill = to_number(field.get("default"))
	frappe.db.set_value(doctype, {fieldname: ["is", "not set"]}, fieldname, fill, update_modified=False)
