"""Docu names an added field from its label with only letters, digits and underscores, and reports a refusal plainly.

The edit script takes the fieldname from field_edits and replies with the labelled problem when validation refuses
the new field. A site without the script, or a script that already has the import, is left unchanged.
"""

import frappe

SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

IMPORT_ANCHOR = "from processa.api.docu import apply_doctype, apply_field_properties\n"
IMPORT_LINE = (
	"from processa.ai_agent_registry.definitions.docu.helpers_field_edits import "
	"fieldname_from_label, plain_validation_reply\n"
)
EDITS = (
	(
		"if frappe.scrub(_label) in _labels:",
		"if _label.lower() in [str(_v).lower() for _v in _labels.values()]:",
	),
	(
		'_new = {"fieldname": frappe.scrub(_label),',
		'_new = {"fieldname": fieldname_from_label(_label, _labels),',
	),
	(
		"reply = frappe.utils.strip_html(str(e)).strip()",
		"reply = plain_validation_reply(str(e), _fields, [_a[3] for _a in _added])",
	),
)


def execute():
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched_script(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched_script(text))


def patched_script(text: str) -> str:
	"""The edit script naming added fields through fieldname_from_label; unchanged when done or an anchor is missing."""
	if IMPORT_LINE in text or any(text.count(old) != 1 for old, _new in EDITS) or text.count(IMPORT_ANCHOR) != 1:
		return text
	for old, new in EDITS:
		text = text.replace(old, new, 1)
	return text.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_LINE, 1)
