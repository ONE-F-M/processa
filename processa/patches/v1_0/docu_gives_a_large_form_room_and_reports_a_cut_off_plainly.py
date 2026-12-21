"""Docu's schema writer gets at least 32768 output tokens, and Finalize replies plainly when the model still runs out.

Both changes are made to the map's own agent configuration and script. A site without them, or with them already
changed, is left alone.
"""

import frappe

WRITER = "Docu – Schema Writer"
WRITER_MIN_TOKENS = 32768
FINALIZE_PATTERN = "Docu%Tool Finalize%"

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
	if frappe.db.exists("AI Agent Configuration", WRITER) and _writer_tokens() < WRITER_MIN_TOKENS:
		frappe.db.set_value("AI Agent Configuration", WRITER, "max_tokens", WRITER_MIN_TOKENS)
		frappe.cache.delete_value("agent_config:docu_schema_writer")
	for name in frappe.get_all("Server Script", filters={"name": ["like", FINALIZE_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched_finalize(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched_finalize(text))


def patched_finalize(text: str) -> str:
	"""The Finalize script with the output-limit reply; unchanged when done or the branch is missing."""
	if LIMIT_TEST in text or text.count(BRANCH_OLD) != 1:
		return text
	return text.replace(BRANCH_OLD, BRANCH_NEW, 1)


def _writer_tokens() -> int:
	return frappe.db.get_value("AI Agent Configuration", WRITER, "max_tokens") or 0
