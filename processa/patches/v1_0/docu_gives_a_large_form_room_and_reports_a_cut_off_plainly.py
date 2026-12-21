"""Docu's Write Schema stage gets 32768 output tokens, and Finalize replies plainly when the model still runs out.

A site without these scripts, or scripts that already carry the change, is left unchanged.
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

IMPORT_ANCHOR = "from processa.api.server_scripts import PROVIDER_ERROR_CODES, turn_failure_text\n"
IMPORT_LINE = (
	"from processa.ai_agent_registry.definitions.docu.helpers_failure_text import "
	"hit_output_limit, output_limit_reply\n"
)
BRANCH_OLD = "        if _error_code in PROVIDER_ERROR_CODES:\n"
BRANCH_NEW = (
	'        if hit_output_limit(_error_code, _tool_error.get("error")):\n'
	"            _reply = output_limit_reply()\n"
	"        elif _error_code in PROVIDER_ERROR_CODES:\n"
)


def execute():
	_edit(WRITE_SCHEMA_PATTERN, patched_write_schema)
	_edit(FINALIZE_PATTERN, patched_finalize)


def patched_write_schema(text: str) -> str:
	"""The Write Schema script with the larger output limit on its model call."""
	return text.replace(CALL_OLD, CALL_NEW, 1) if text.count(CALL_OLD) == 1 else text


def patched_finalize(text: str) -> str:
	"""The Finalize script with the output-limit reply; unchanged when done or an anchor is missing."""
	if IMPORT_LINE in text or text.count(BRANCH_OLD) != 1 or text.count(IMPORT_ANCHOR) != 1:
		return text
	text = text.replace(BRANCH_OLD, BRANCH_NEW, 1)
	return text.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_LINE, 1)


def _edit(pattern: str, patched) -> None:
	for name in frappe.get_all("Server Script", filters={"name": ["like", pattern]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched(text))
