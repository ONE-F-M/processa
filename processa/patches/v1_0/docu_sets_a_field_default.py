"""Docu's field editor sets a default value on an added or an existing field and says when a default was not set.

The Field Property Editor prompt gains the default rule, Docu: Lib Schema gains two functions and accepts default
when it reads a change back, and the edit script calls them. A site without them, or already changed, is left alone.
"""

import frappe

AGENT_ID = "docu_agent"
SUB_AGENT_ID = "field_property_editor"
LIBRARY = "Docu: Lib Schema"
SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

RESPOND = "\nRespond with ONLY a JSON object:"
DEFAULT_RULE = (
	"\nA default value is the default property. add_field takes an optional default key and set_property takes "
	"the property default, with the value as plain text. When the user asks for a field that defaults to a value, "
	"return it as the default of the same add_field operation. A dropdown default must be one of its options, "
	"spelled exactly as in options.\n"
)

LIB_FUNCTIONS = '''

def default_for_new_field(op: dict) -> tuple:
	default = frappe.utils.cstr(op.get("default")).strip()
	if not default:
		return "", ""
	if (op.get("fieldtype") or "") == "Select":
		choices = [c.strip() for c in frappe.utils.cstr(op.get("options")).splitlines() if c.strip()]
		if default not in choices:
			label = (op.get("label") or "").strip()
			return "", frappe._("The default for {0} was not set because {1} is not one of its choices ({2}).").format(
				label, default, ", ".join(choices)
			)
	return default, ""


def new_default_lines(doctype: str, defaults: list) -> tuple:
	meta = frappe.get_meta(doctype, cached=False)
	done, missed = [], []
	for fieldname, label, default in defaults:
		field = meta.get_field(fieldname)
		if not field:
			continue
		if (field.default or "") == default:
			done.append(frappe._("{0} now defaults to {1}.").format(label, default))
		else:
			missed.append(frappe._("The default for {0} was not saved.").format(label))
	return done, missed
'''

LIB_EDITS = (
	('if prop in ("depends_on", "label"):', 'if prop in ("depends_on", "label", "default"):'),
	('"read_only": "read-only setting",\n', '"read_only": "read-only setting",\n\t\t"default": "default value",\n'),
)

SCRIPT_EDITS = (
	("    _unsaved = []\n", "    _unsaved = []\n    _defaults = []\n"),
	(
		'                _new = {"fieldname": _schema.fieldname_from_label(_label, _labels), "label": _label}\n',
		'                _new = {"fieldname": _schema.fieldname_from_label(_label, _labels), "label": _label}\n'
		"                _default, _default_note = _schema.default_for_new_field(_op)\n"
		"                if _default:\n"
		'                    _new["default"] = _default\n'
		'                    _defaults.append((_new["fieldname"], _label, _default))\n'
		"                if _default_note:\n"
		"                    _unsaved.append(_default_note)\n",
	),
	(
		"    if _lines and not reply:\n",
		"    if _defaults and not reply:\n"
		"        _done_defaults, _missed_defaults = _schema.new_default_lines(doctype, _defaults)\n"
		"        _lines = _lines + _done_defaults\n"
		"        _unsaved = _unsaved + _missed_defaults\n"
		"    if _lines and not reply:\n",
	),
)


def execute():
	text = frappe.db.get_value("Server Script", LIBRARY, "script")
	if text is not None and patched_library(text) != text:
		frappe.db.set_value("Server Script", LIBRARY, "script", patched_library(text))
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		script = frappe.db.get_value("Server Script", name, "script") or ""
		if patched_script(script) != script:
			frappe.db.set_value("Server Script", name, "script", patched_script(script))
	config = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if config:
		_patch_prompt(config)


def patched_library(text: str) -> str:
	"""The library with the default functions added and default accepted on read-back; unchanged when done."""
	if "def default_for_new_field" in text or any(text.count(old) != 1 for old, _new in LIB_EDITS):
		return text
	for old, new in LIB_EDITS:
		text = text.replace(old, new, 1)
	return text.rstrip("\n") + "\n" + LIB_FUNCTIONS


def patched_script(text: str) -> str:
	"""The edit script carrying a new field's default and reporting one it could not set; unchanged when done."""
	if "_schema.default_for_new_field" in text or any(text.count(old) != 1 for old, _new in SCRIPT_EDITS):
		return text
	for old, new in SCRIPT_EDITS:
		text = text.replace(old, new, 1)
	return text


def patched_prompt(text: str) -> str:
	"""The editor prompt with the default rule before the response format; unchanged when it has it or lacks the anchor."""
	if DEFAULT_RULE in text or text.count(RESPOND) != 1:
		return text
	return text.replace(RESPOND, DEFAULT_RULE + RESPOND, 1)


def _patch_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id == SUB_AGENT_ID and patched_prompt(row.prompt_text or "") != row.prompt_text:
			row.prompt_text = patched_prompt(row.prompt_text)
			doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
			frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
