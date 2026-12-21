"""Docu's Write Schema stage gets 32768 output tokens, and Finalize replies plainly when the model still runs out.

Both changes are made to the map's own scripts. A site without them, or with them already changed, is left alone.
"""

import frappe

WRITE_SCHEMA_PATTERN = "Docu%Tool Write Schema"
FINALIZE_PATTERN = "Docu%Tool Finalize%"

WRITE_SCHEMA_MAX_TOKENS = 32768
CALL_OLD = 'draft = run_sync(_adapter.complete(system=_system, user=prompt, tools=_writer_tools)).text or ""'
CALL_NEW = (
	"draft = run_sync(_adapter.complete(system=_system, user=prompt, tools=_writer_tools, "
	f'max_tokens={WRITE_SCHEMA_MAX_TOKENS})).text or ""'
)

LIMIT_TEST = '_error_code == "LLMTruncatedError" or "token output limit" in (_tool_error.get("error") or "")'
BRANCH_OLD = "        if _error_code in PROVIDER_ERROR_CODES:\n"
BRANCH_NEW = (
	f"        if {LIMIT_TEST}:\n"
	"            _reply = frappe._(\n"
	'                "This change is too big for the model to write in one go. Ask for a smaller part of it, "\n'
	'                "such as one field or one section, and I will make it."\n'
	"            )\n"
	"        elif _error_code in PROVIDER_ERROR_CODES:\n"
)


def execute():
	_edit(WRITE_SCHEMA_PATTERN, patched_write_schema)
	_edit(FINALIZE_PATTERN, patched_finalize)


def patched_write_schema(text: str) -> str:
	"""The Write Schema script with the larger output limit on its model call."""
	return text.replace(CALL_OLD, CALL_NEW, 1) if text.count(CALL_OLD) == 1 else text


def patched_finalize(text: str) -> str:
	"""The Finalize script with the output-limit reply; unchanged when done or the branch is missing."""
	if LIMIT_TEST in text or text.count(BRANCH_OLD) != 1:
		return text
	return text.replace(BRANCH_OLD, BRANCH_NEW, 1)


def _edit(pattern: str, patched) -> None:
	for name in frappe.get_all("Server Script", filters={"name": ["like", pattern]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched(text))
