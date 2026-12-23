"""Docu names an added field from its label with only letters, digits and underscores, and reports a refusal plainly.

The two functions are added to the Docu: Lib Schema library and the edit script calls them. A site without the
library or script, or with the change already made, is left alone.
"""

import frappe

LIBRARY = "Docu: Lib Schema"
SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

LIB_FUNCTIONS = '''

def fieldname_from_label(label: str, taken) -> str:
	import re
	import unicodedata

	ascii_label = unicodedata.normalize("NFKD", label or "").encode("ascii", "ignore").decode()
	base = re.sub(r"[^a-z0-9]+", "_", ascii_label.lower()).strip("_") or "field"
	if base[0].isdigit():
		base = "field_" + base
	name, suffix = base, 1
	while name in taken or name in reserved_fieldnames():
		suffix += 1
		name = base + "_" + str(suffix)
	return name


def plain_validation_reply(message: str, fields: list, requested: list) -> str:
	import re

	problems = []
	for part in re.split(r"<br\\s*/?>", message)[1:]:
		found = re.match(r"^field #(\\d+)(?: \\([^)]*\\))?: (.*)$", frappe.utils.strip_html(part).strip())
		if not found:
			return frappe.utils.strip_html(message).strip()
		index = int(found.group(1)) - 1
		label = (fields[index].get("label") or fields[index].get("fieldname")) if index < len(fields) else None
		problems.append(label + ": " + found.group(2) if label else found.group(2))
	if not problems:
		return frappe.utils.strip_html(message).strip()
	head = frappe._("I could not make that change.")
	if requested:
		head = frappe._("I could not add {0}.").format(", ".join(requested))
	return head + "\\n- " + "\\n- ".join(problems)
'''

EDITS = (
	(
		"if frappe.scrub(_label) in _labels:",
		"if _label.lower() in [str(_v).lower() for _v in _labels.values()]:",
	),
	(
		'_new = {"fieldname": frappe.scrub(_label),',
		'_new = {"fieldname": _schema.fieldname_from_label(_label, _labels),',
	),
	(
		"reply = frappe.utils.strip_html(str(e)).strip()",
		"reply = _schema.plain_validation_reply(str(e), _fields, [_a[3] for _a in _added])",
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


def patched_library(text: str) -> str:
	"""The library with the two functions appended; unchanged when it already has them."""
	return text if "def fieldname_from_label" in text else text.rstrip("\n") + "\n" + LIB_FUNCTIONS


def patched_script(text: str) -> str:
	"""The edit script naming added fields through the library; unchanged when done or an anchor is missing."""
	if "_schema.fieldname_from_label" in text or any(text.count(old) != 1 for old, _new in EDITS):
		return text
	for old, new in EDITS:
		text = text.replace(old, new, 1)
	return text
