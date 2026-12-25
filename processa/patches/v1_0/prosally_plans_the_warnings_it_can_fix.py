"""Beside other edits, ProsAlly plans and applies the warnings it can fix and promises no line fixes."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

CONTEXT = "ProsAlly: Lib Context"
CLASSIFY = "ProsAlly – Tool Classify Intent v2"
MODIFY = "ProsAlly – Tool Modify Process v2"

SEARCH = "def search_dms_for_turn("
HELPERS = r'''def mixed_lint_request(texts: list) -> str:
	"""The newest message that is not a yes or a no, when it asks for a lint fix beside other edits, else ""."""
	newest = next((text for text in texts if text and not confirmation_reply(text)), "")
	return newest if lint_also_asked(newest) else ""


def without_lint_request(text: str) -> str:
	return _lint_fix_request().sub(" ", text)


def findings_beside_edits(request: str, found: dict | None, scope_id: str) -> list:
	"""The fixable findings to fix with the edits; none when the lint remark is about how lines are drawn."""
	import re

	remark = " ".join(match.group(0) for match in _lint_fix_request().finditer(request))
	if not found or re.search(r"cross|overlap|intersect|layout", remark, re.I):
		return []
	return [finding for finding in found["fix"] if finding["owner"] == scope_id]


def without_line_promises(summary: str | dict) -> str | dict:
	"""The summary without the sentences about crossing or overlapping lines."""
	import re

	def keep(text):
		sentences = re.split(r"(?<=[.!?])\s+", str(text))
		return " ".join(s for s in sentences if not re.search(r"cross|overlap|tidy|lay(?:ing)? ?out", s, re.I))

	if isinstance(summary, dict):
		steps = [keep(step) for step in summary.get("steps") or []]
		return dict(summary, intro=keep(summary.get("intro") or ""), steps=[step for step in steps if step])
	return "\n".join(keep(line) for line in (summary or "").split("\n"))


'''

FIND = r'''        _person = "\n".join("- {}: {}".format(_replies.quoted(f["name"]), f["message"]) for f in (_found or {}).get("left", []))
'''
FIND_AND_PLAN = FIND + r'''        _asked = _ctx_lib.without_lint_request(message)
        _beside = _ctx_lib.findings_beside_edits(message, _found, scope["id"] if scope else "")
        if _beside:
            _parts.append("The person also asks to fix these lint findings. List these fixes in the summary with the other changes:\n" + _replies.lint_prompt({"scope": scope, "fix": _beside}))
'''
PROMISE = r'''        _parts.append("A person has to fix these warnings in the editor. In the summary, never say you will fix, tidy or lay out anything for them:\n" + _person)
'''
NO_MENTION = r'''        _parts.append("Warnings about how lines and shapes are drawn are handled separately. Leave them out of the summary.")
'''
PERSON_START = '    _person = ""\n    if _ctx_lib.lint_also_asked(message):\n'
ASKED_START = '    _person = ""\n    _asked = message\n    if _ctx_lib.lint_also_asked(message):\n'
MESSAGE = '    _parts.append("User message: " + message)\n'
MESSAGE_WITHOUT_REMARK = '    _parts.append("User message: " + _asked)\n'
QUESTION = '        if _person:\n            question = frappe._("I cannot do this part'
SUMMARY_THEN_QUESTION = (
	"        if _person:\n            summary = _ctx_lib.without_line_promises(summary)\n"
	'            question = frappe._("I cannot do this part'
)

GHOST = "if ghost:\n    initial_prompt = initial_prompt + "
MODIFY_BESIDE = r'''_mixed = _ctx_lib.mixed_lint_request(_scope_texts)
if _mixed:
    _found = _xml_lib.lint_findings(current_xml, turn.get("lint_issues") or [], turn.get("scope_id", ""))
    _beside = _ctx_lib.findings_beside_edits(_mixed, _found, scope["id"] if scope else "")
    if _beside:
        initial_prompt = initial_prompt + "\n\nThe person also asked to fix these lint findings. Fix them as well as the requested change, keeping every existing id. Do not remove a step unless a finding says it is superfluous.\n" + _replies.lint_prompt({"scope": scope, "fix": _beside})
'''

CONTEXT_EDITS = ((SEARCH, HELPERS + SEARCH),)
CLASSIFY_EDITS = (
	(PERSON_START, ASKED_START),
	(FIND, FIND_AND_PLAN),
	(PROMISE, NO_MENTION),
	(MESSAGE, MESSAGE_WITHOUT_REMARK),
	(QUESTION, SUMMARY_THEN_QUESTION),
)
MODIFY_EDITS = ((GHOST, MODIFY_BESIDE + GHOST),)


def execute():
	# Both tool steps call the new library functions, so they change only when the library has them.
	if frappe.db.exists("Server Script", CONTEXT):
		apply_edits("Server Script", CONTEXT, "script", CONTEXT_EDITS, "def mixed_lint_request(")
		if "def mixed_lint_request(" not in frappe.db.get_value("Server Script", CONTEXT, "script"):
			return
	for name, edits, marker in (
		(CLASSIFY, CLASSIFY_EDITS, "findings_beside_edits("),
		(MODIFY, MODIFY_EDITS, "mixed_lint_request("),
	):
		if frappe.db.exists("Server Script", name):
			apply_edits("Server Script", name, "script", edits, marker)
