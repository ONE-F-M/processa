"""Docu reads the form back after a show-when or flag edit, says it in plain words, and aims at the section row.

The edit script calls apply_confirmed_properties instead of apply_field_properties, and the Field Property Editor
prompt names the section row when a section and a field share a label. A site without them is left unchanged.
"""

import frappe

AGENT_ID = "docu_agent"
SUB_AGENT_ID = "field_property_editor"
SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

IMPORT_ANCHOR = "from processa.api.docu import apply_doctype, apply_field_properties\n"
IMPORT_LINE = (
	"from processa.ai_agent_registry.definitions.docu.helpers_property_changes import "
	"apply_confirmed_properties\n"
)
CALL_OLD = "_lines = _lines + apply_field_properties(doctype, _props)"
CALL_NEW = "_lines = _lines + apply_confirmed_properties(doctype, _props)"

SECTION_OLD = "For a section, set depends_on on its Section Break row, matched by label."
SECTION_NEW = (
	SECTION_OLD + " When a section and a field or table share a label, use the Section Break row "
	"unless the user says field or table."
)


def execute():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if name:
		_patch_prompt(name)
	for script in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", script, "script") or ""
		if patched_script(text) != text:
			frappe.db.set_value("Server Script", script, "script", patched_script(text))


def patched_script(text: str) -> str:
	"""The edit script applying property changes through apply_confirmed_properties; unchanged when done."""
	if IMPORT_LINE in text or text.count(CALL_OLD) != 1 or text.count(IMPORT_ANCHOR) != 1:
		return text
	text = text.replace(CALL_OLD, CALL_NEW, 1)
	return text.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_LINE, 1)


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
