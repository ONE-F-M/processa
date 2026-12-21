"""Docu reads the form back after a show-when or flag edit, says it in plain words, and aims at the section row.

Three functions are added to the Docu: Lib Schema library, the edit script calls them around its property edit, and
the Field Property Editor prompt names the section row when a section and a field share a label. A site without
them, or with the change already made, is left alone.
"""

import frappe

AGENT_ID = "docu_agent"
SUB_AGENT_ID = "field_property_editor"
LIBRARY = "Docu: Lib Schema"
SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

LIB_FUNCTIONS = '''

def aim_at_section(doctype: str, change: dict) -> dict:
	meta = frappe.get_meta(doctype)
	field = meta.get_field(change.get("fieldname"))
	label = (field.label or "").strip().lower() if field else ""
	if not label or field.fieldtype == "Section Break" or change.get("property") not in ("depends_on", "hidden"):
		return change
	sections = []
	for _f in meta.fields:
		if _f.fieldtype == "Section Break" and (_f.label or "").strip().lower() == label:
			sections.append(_f)
	if len(sections) > 1:
		frappe.throw(frappe._("More than one section is called {0}. Which one do you mean?").format(field.label))
	if not sections:
		return change
	aimed = dict(change)
	aimed["fieldname"] = sections[0].fieldname
	return aimed


def confirm_properties(doctype: str, changes: list, lines: list) -> None:
	if lines and lines[0].startswith("Proposed, not applied"):
		return
	words = {
		"depends_on": "show-when condition",
		"label": "label",
		"hidden": "hidden setting",
		"reqd": "mandatory setting",
		"read_only": "read-only setting",
	}
	meta = frappe.get_meta(doctype)
	for change in changes:
		field, prop = meta.get_field(change["fieldname"]), change["property"]
		if prop in ("depends_on", "label"):
			held = (field.get(prop) or "").strip() == str(change.get("value") or "").strip()
		else:
			held = int(field.get(prop) or 0) == int(bool(frappe.utils.sbool(change.get("value"))))
		if not held:
			frappe.throw(
				frappe._("The change to {0} did not take effect: after saving, the form still has the old {1}.").format(
					field.label or field.fieldname, frappe._(words[prop])
				)
			)


def plain_property_lines(doctype: str, changes: list, lines: list) -> list:
	import re

	meta = frappe.get_meta(doctype)
	proposed = bool(lines) and lines[0].startswith("Proposed, not applied")
	plain = []
	for change, line in zip(changes, lines):
		if change["property"] != "depends_on":
			plain.append(line)
			continue
		label = meta.get_field(change["fieldname"]).label or change["fieldname"]
		condition = str(change.get("value") or "").strip()
		found = re.match(r"^eval:(!?)doc\\.(\\w+)(?:==(['\\"])(.*)\\3)?$", condition)
		target = meta.get_field(found.group(2)) if found else None
		if not condition:
			sentence = frappe._("{0} always shows.").format(label)
		elif not target:
			sentence = frappe._("{0} now shows only when the condition you gave holds.").format(label)
		else:
			name = target.label or target.fieldname
			state = frappe._("ticked") if target.fieldtype == "Check" else frappe._("filled in")
			if found.group(4) is not None:
				sentence = frappe._("{0} now shows only when {1} is {2}.").format(label, name, found.group(4))
			elif found.group(1):
				sentence = frappe._("{0} is now hidden when {1} is {2}.").format(label, name, state)
			else:
				sentence = frappe._("{0} now shows only when {1} is {2}.").format(label, name, state)
		plain.append(frappe._("Proposed, not applied: {0}").format(sentence) if proposed else sentence)
	return plain
'''

CALL_OLD = "            _lines = _lines + apply_field_properties(doctype, _props)\n"
CALL_NEW = (
	"            _aimed = []\n"
	"            for _p in _props:\n"
	"                _aimed.append(_schema.aim_at_section(doctype, _p))\n"
	"            _props = _aimed\n"
	"            _applied = apply_field_properties(doctype, _props)\n"
	"            _schema.confirm_properties(doctype, _props, _applied)\n"
	"            _lines = _lines + _schema.plain_property_lines(doctype, _props, _applied)\n"
)

SECTION_OLD = "For a section, set depends_on on its Section Break row, matched by label."
SECTION_NEW = (
	SECTION_OLD + " When a section and a field or table share a label, use the Section Break row "
	"unless the user says field or table."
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
	"""The library with the three functions appended; unchanged when it already has them."""
	return text if "def aim_at_section" in text else text.rstrip("\n") + "\n" + LIB_FUNCTIONS


def patched_script(text: str) -> str:
	"""The edit script applying property changes through the library; unchanged when done or the call is missing."""
	if "_schema.confirm_properties" in text or text.count(CALL_OLD) != 1:
		return text
	return text.replace(CALL_OLD, CALL_NEW, 1)


def patched_prompt(text: str) -> str:
	"""The editor prompt with the shared-label rule; unchanged when it has it or lacks the anchor."""
	if SECTION_NEW in text or text.count(SECTION_OLD) != 1:
		return text
	return text.replace(SECTION_OLD, SECTION_NEW, 1)


def _patch_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id == SUB_AGENT_ID and patched_prompt(row.prompt_text or "") != row.prompt_text:
			row.prompt_text = patched_prompt(row.prompt_text)
			doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
			frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
