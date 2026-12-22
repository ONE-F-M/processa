"""Docu adds a field from plain wording such as "add a field for PAM file" and never says a field was not found.

The Field Property Editor prompt maps file words to Attach and answers every add request with add_field. The edit
script asks what to add when no operation comes back. A site without the prompt or script is left unchanged.
"""

import json

import frappe

AGENT_ID = "docu_agent"
SUB_AGENT_ID = "field_property_editor"
SCRIPT_PATTERN = "Docu%Tool Edit Field Property v2"

TYPE_OLD = "table = Table."
TYPE_NEW = "table = Table, file or attachment or upload or document = Attach, image or photo = Attach Image."
RESPOND = "\nRespond with ONLY a JSON object:"
ADD_RULE = (
	'\nAn add request ("add a field for PAM file", "add a checkbox for X") always returns an add_field operation: '
	"the label is the thing named, written as a title (PAM File), and the type is the best match from the type words. "
	"When no word fits, the type is Data.\n"
)
EMPTY_OLD = 'Return {"operations": []} when the request names no field or section you can find.'
EMPTY_NEW = (
	'Return {"operations": []} when the request names no field or section you can find '
	"and is not a request to add a field."
)

OLD_TEXT = (
	"I couldn't find that field or section on {0}. Which one do you mean? "
	"Give its label as it appears on the form."
)
NEW_TEXT = (
	"I could not tell what to change on {0}. To add a field, give its label and type; "
	"to change one, give its label as it appears on the form."
)
REPLY_OLD = f"frappe._({json.dumps(OLD_TEXT)})"
REPLY_NEW = f"frappe._({json.dumps(NEW_TEXT)})"


def execute():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if name:
		_patch_prompt(name)
	for script in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", script, "script") or ""
		if patched_script(text) != text:
			frappe.db.set_value("Server Script", script, "script", patched_script(text))


def patched_prompt(text: str) -> str:
	"""The editor prompt with the file words and the add rule; unchanged when it has them or lacks an anchor."""
	if ADD_RULE in text or TYPE_OLD not in text or RESPOND not in text or EMPTY_OLD not in text:
		return text
	text = text.replace(TYPE_OLD, TYPE_NEW, 1).replace(EMPTY_OLD, EMPTY_NEW, 1)
	return text.replace(RESPOND, ADD_RULE + RESPOND, 1)


def patched_script(text: str) -> str:
	"""The edit script with the empty-result reply that asks what to add."""
	return text.replace(REPLY_OLD, REPLY_NEW, 1)


def _patch_prompt(name: str) -> None:
	doc = frappe.get_doc("AI Agent Configuration", name)
	for row in doc.sub_prompts:
		if row.sub_agent_id == SUB_AGENT_ID and patched_prompt(row.prompt_text or "") != row.prompt_text:
			row.prompt_text = patched_prompt(row.prompt_text)
			doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
			frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
