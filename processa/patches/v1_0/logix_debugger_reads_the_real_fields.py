"""The Logix debug stage sees the real fields and child tables of the DocTypes a script and request refer to.

Edits the replies and debug libraries, Build Context and the debugger prompt on the site.
A text without the anchors, or already changed, is left alone.
"""

import frappe

REPLIES = "Logix: Lib Replies"
DEBUG = "Logix: Lib Debug"
BUILD_CONTEXT = "Logix \u2013 Build Context"
AGENT = "logix"
AGENT_ID = "logix_agent"
SUB_AGENT_ID = "script_debugger"

INPUTS_OLD = (
	"def doctype_inputs(user_text: str, process_context: dict | None, current_script: str) -> dict:\n"
)
INPUTS_NEW = (
	"def doctype_inputs(\n"
	'\tuser_text: str, process_context: dict | None, current_script: str, original_script_content: str = ""\n'
	") -> dict:\n"
)
NAMES_OLD = '\tnames, missing = _turn_doctypes(user_text or "", process_context or {}, current_script)\n'
NAMES_NEW = NAMES_OLD + (
	'\tcode = _saved_script(current_script) + "\\n" + (original_script_content or "")\n'
	'\tnames = list(dict.fromkeys(names + _mentioned_doctypes(user_text or "", code)))[: _max_doctypes() + 2]\n'
)

MENTION_FUNCTIONS = '''

def _mentioned_doctypes(user_text: str, code: str) -> list[str]:
	"""DocTypes the script quotes and those the request names in capitals, with no trigger word needed."""
	import re

	quoted_names = re.findall(r"""["']([A-Z][\\w -]{1,60})["']""", code + "\\n" + user_text)
	found = [name for name in quoted_names if _is_doctype(name)]
	prose = _code_fence().sub(" ", user_text)
	for run in re.finditer(r"[A-Z][\\w-]*(?:[ \\t]+[A-Z][\\w-]*)*", prose):
		before = prose[: run.start()].rstrip()
		name = _longest_doctype(run.group(0).split(), not before or before[-1] in ".!?")
		if name:
			found.append(name)
	return found


def _longest_doctype(words: list[str], starts_sentence: bool) -> str | None:
	"""The longest run of words that names a DocType; one word opening a sentence does not count."""
	for size in range(len(words), 0, -1):
		for start in range(len(words) - size + 1):
			name = " ".join(words[start : start + size])
			if not (size == 1 and start == 0 and starts_sentence) and _is_doctype(name):
				return name
	return None
'''

CALL_OLD = 'task_data.get("process_context"), task_data.get("current_script")),\n'
CALL_NEW = (
	'task_data.get("process_context"), task_data.get("current_script"), '
	'task_data.get("original_script_content")),\n'
)

FIELDS_OLD = "\tparts.append(f\"What the person says: {turn.get('user_text') or ''}\")\n"
FIELDS_NEW = FIELDS_OLD + (
	'\tif turn.get("doctype_fields"):\n'
	"\t\timport json\n"
	"\n"
	'\t\tfields = json.dumps(turn["doctype_fields"], separators=(",", ":"))\n'
	'\t\tparts.append(f"Real fields and child tables on this site of the DocTypes involved:\\n{fields}")\n'
)

RULE = (
	"The request lists the real fields and child tables of the DocTypes involved. Check every DocType, child "
	"table and field name the script uses against that list before you say the script is fine. If one is "
	'wrong, fix only that and say in "explanation" which name was wrong and what the real one is. If all are '
	'right, say in "explanation" which DocTypes and child tables you checked, then name the data to check.'
)


def execute():
	_edit_script(REPLIES, patched_replies)
	_edit_script(DEBUG, patched_debug)
	_edit_script(BUILD_CONTEXT, patched_build_context)
	_edit_prompt()


def patched_replies(text: str) -> str:
	"""The replies library also finding quoted and bare DocType names; unchanged when done."""
	if "def _mentioned_doctypes" in text or any(text.count(old) != 1 for old in (INPUTS_OLD, NAMES_OLD)):
		return text
	text = text.replace(INPUTS_OLD, INPUTS_NEW, 1).replace(NAMES_OLD, NAMES_NEW, 1)
	return text.rstrip("\n") + "\n" + MENTION_FUNCTIONS


def patched_debug(text: str) -> str:
	"""The debug library putting the real fields into the debug prompt; unchanged when done."""
	if "Real fields and child tables" in text or text.count(FIELDS_OLD) != 1:
		return text
	return text.replace(FIELDS_OLD, FIELDS_NEW, 1)


def patched_build_context(text: str) -> str:
	"""Build Context passing the editor's script to doctype_inputs; unchanged when done."""
	call = "_replies.doctype_inputs("
	if text.count(call) != 1 or CALL_NEW in text:
		return text
	head, tail = text.split(call)
	return head + call + tail.replace(CALL_OLD, CALL_NEW, 1)


def patched_prompt(text: str) -> str:
	"""The debugger prompt told to check names against the real fields; unchanged when done."""
	if not text or RULE in text:
		return text
	return text.rstrip("\n") + "\n\n" + RULE


def _edit_script(name: str, patched) -> None:
	text = frappe.db.get_value("Server Script", name, "script")
	if text is not None and patched(text) != text:
		frappe.db.set_value("Server Script", name, "script", patched(text))


def _edit_prompt() -> None:
	if not frappe.db.exists("AI Agent Configuration", AGENT):
		return
	doc = frappe.get_doc("AI Agent Configuration", AGENT)
	for row in doc.sub_prompts:
		if row.sub_agent_id == SUB_AGENT_ID and patched_prompt(row.prompt_text or "") != row.prompt_text:
			row.prompt_text = patched_prompt(row.prompt_text)
			doc.save(ignore_permissions=True)  # patch edits a seeded prompt with no user session
			frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
