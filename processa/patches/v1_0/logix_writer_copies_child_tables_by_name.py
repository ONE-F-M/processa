"""Logix looks up child tables by their real names and the writer sees what was looked up.

Edits the reference database tool and the Logix and Script Writer prompts on the site.
A text without the anchor, or already changed, is left alone.
"""

import frappe

REFERENCE = "Logix \u2013 Tool Reference Database"
ORCHESTRATOR = ("logix", "logix_agent")
WRITER = ("Logix \u2013 Script Writer", "logix_script_writer")

REQD_OLD = '                    "reqd": bool(_f.reqd),\n                })\n'
REQD_NEW = REQD_OLD + (
	'                if _f.fieldtype in ("Table", "Table MultiSelect"):\n'
	'                    _fields[-1]["options"] = _f.options\n'
)
RESULT_OLD = '        result["fields"] = _fields\n'
RESULT_NEW = RESULT_OLD + (
	"        # The writer reads the turn, not this result, so the lookup is kept there with its child tables.\n"
	'        _replies = import_script("Logix: Lib Replies")\n'
	"        from processa.processa_engine.agent_runtime.turn_state import get_turn, update_turn\n"
	'        _known = dict(get_turn(context_docname).get("doctype_fields") or {})\n'
	"        _known[_doctype] = _replies.field_list(_doctype)\n"
	"        update_turn(context_docname, doctype_fields=_known)\n"
)

ORCHESTRATOR_RULE = (
	"Child tables: a reference_database result gives each Table field its child DocType in options. When the "
	"request reads or fills a child table, call reference_database for the parent DocType and then for each "
	"child DocType in options, before write_script."
)
WRITER_RULE = (
	"Child tables: use the exact table fieldname and child DocType name you are given, and copy only columns "
	"listed for that child DocType. Never find a table by matching part of a name. If the request clearly asks "
	"for an auto fill and the target table is not known, say in one sentence which detail is missing and still "
	"write the part that is known. Your words outside the code describe only what this script does, never what "
	"changed from an earlier version."
)


def execute():
	_edit_reference_tool()
	_edit_prompt(ORCHESTRATOR, ORCHESTRATOR_RULE)
	_edit_prompt(WRITER, WRITER_RULE)


def patched_reference(text: str) -> str:
	"""The reference tool naming child DocTypes and keeping the lookup; unchanged when done."""
	if "_known" in text or any(text.count(old) != 1 for old in (REQD_OLD, RESULT_OLD)):
		return text
	return text.replace(REQD_OLD, REQD_NEW, 1).replace(RESULT_OLD, RESULT_NEW, 1)


def patched_prompt(text: str, rule: str) -> str:
	"""A prompt with the child table rule appended; unchanged when done."""
	if not text or rule in text:
		return text
	return text.rstrip("\n") + "\n\n" + rule


def _edit_reference_tool() -> None:
	text = frappe.db.get_value("Server Script", REFERENCE, "script")
	if text is not None and patched_reference(text) != text:
		frappe.db.set_value("Server Script", REFERENCE, "script", patched_reference(text))


def _edit_prompt(agent: tuple[str, str], rule: str) -> None:
	name, agent_id = agent
	if not frappe.db.exists("AI Agent Configuration", name):
		return
	doc = frappe.get_doc("AI Agent Configuration", name)
	if patched_prompt(doc.system_prompt or "", rule) != doc.system_prompt:
		doc.system_prompt = patched_prompt(doc.system_prompt, rule)
		doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
		frappe.cache.delete_value(f"agent_config:{agent_id}")
