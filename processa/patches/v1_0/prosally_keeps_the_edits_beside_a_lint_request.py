"""A request that names edits beside a lint remark keeps the edits, and says which warnings need a person."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

CONTEXT = "ProsAlly: Lib Context"
CLASSIFY = "ProsAlly – Tool Classify Intent v2"

SEARCH = "def search_dms_for_turn("
OTHER = '\tother = " ".join(s for s in sentences if s not in lint)\n'
OTHER_BESIDE_THE_LINT_WORDS = '\tother = " ".join(_lint_fix_request().sub(" ", s) for s in sentences)\n'
RESULT = '\treturn bool(lint) and not re.search(r"\\b(?:add|create|insert|rename|replace|connect)\\b", other, re.I)\n'
RESULT_WITH_CHANGES = r'''	edit = r"(?<!not )(?<!n't )\b(?:add|create|insert|rename|replace|connect|update|change|move|remove|delete)\b(?!\s+nothing)"
	return bool(lint) and not re.search(edit, other, re.I)
'''
LINT_ALSO_ASKED = r'''def lint_also_asked(text: str) -> bool:
	"""True when the message asks to fix lint findings and also asks for another change."""
	from processa.ai_agent_memory.text_clean import strip_html

	import re

	plain = "\n".join(strip_html(line) for line in re.split(r"\n|<br\s*/?>|</(?:p|li|div)>", text or ""))
	return bool(_lint_fix_request().search(plain)) and not lint_fix_requested([text])


'''

FINDINGS = "    lint_fix = None\n    lint_none = False\n"
FIND_PERSON_WARNINGS = r'''    _person = ""
    if _ctx_lib.lint_also_asked(message):
        _found = _xml_lib.lint_findings(current_xml, turn.get("lint_issues") or [], turn.get("scope_id", ""))
        _person = "\n".join("- {}: {}".format(_replies.quoted(f["name"]), f["message"]) for f in (_found or {}).get("left", []))
    if _person:
        _parts.append("A person has to fix these warnings in the editor. In the summary, never say you will fix, tidy or lay out anything for them:\n" + _person)
'''
REPLY = '        response_text = _replies.join_confirmation(summary, question)\n'
NAME_PERSON_WARNINGS = r'''        if _person:
            question = frappe._("I cannot do this part, because changing the steps and paths does not fix it. A person needs to do it in the editor:") + "\n" + _person + "\n\n" + question
'''

CONTEXT_EDITS = (
	(OTHER, OTHER_BESIDE_THE_LINT_WORDS),
	(RESULT, RESULT_WITH_CHANGES),
	(SEARCH, LINT_ALSO_ASKED + SEARCH),
)
CLASSIFY_EDITS = (
	(FINDINGS, FIND_PERSON_WARNINGS + FINDINGS),
	(REPLY, NAME_PERSON_WARNINGS + REPLY),
)


def execute():
	# The classify step calls the new library function, so it changes only when the library has it.
	if frappe.db.exists("Server Script", CONTEXT):
		apply_edits("Server Script", CONTEXT, "script", CONTEXT_EDITS, "def lint_also_asked(")
		if "def lint_also_asked(" not in frappe.db.get_value("Server Script", CONTEXT, "script"):
			return
	if frappe.db.exists("Server Script", CLASSIFY):
		apply_edits("Server Script", CLASSIFY, "script", CLASSIFY_EDITS, "lint_also_asked(")
