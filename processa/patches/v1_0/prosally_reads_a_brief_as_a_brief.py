"""ProsAlly takes a process brief as a brief, and reads a process's only map before it is activated."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

CONTEXT = "ProsAlly: Lib Context"
REPLIES = "ProsAlly: Lib Replies"

LINT_VERB = r'''		r"\b(?:fix|resolve|clear|clean\s*up|correct|repair|solve|sort\s*out)\b[^.:]{0,60}\b(?:lint(?:ing)?|linter|warnings?|errors?|issues?|problems?)\b"
'''
LINT_VERB_OPENS_A_SENTENCE = r'''		r"(?:^|[.!?;,\n])[ \t]*(?:(?:[-*]|\d+[.)])[ \t]+)?"
		r"(?:(?:please|pls|kindly|also|and|then|now|next|yes|can you|could you|help me(?: to)?|i (?:want|need)(?: you)? to)[ ,]+)*"
		r"(?:fix|resolve|clear|clean\s*up|correct|repair|solve|sort\s*out)\b[^.:]{0,60}\b(?:lint(?:ing)?|linter|warnings?|errors?|issues?|problems?)\b"
'''

ACTIVE_MAP = '''	"""The saved map open in the turn: its diagram name, else the active map of its process."""
	if turn.get("diagram_name"):
		return turn["diagram_name"]
	process = turn.get("process_name")
	return (
		process
		and frappe.db.get_value(_tools_process_digest_doctype(), {"process_name": process, "is_active": 1})
	) or ""
'''
ACTIVE_OR_ONLY_MAP = '''	"""The saved map open in the turn: its diagram name, else its process's active or only map."""
	if turn.get("diagram_name"):
		return turn["diagram_name"]
	process = turn.get("process_name")
	if not process:
		return ""
	maps = frappe.get_all(
		_tools_process_digest_doctype(),
		filters={"process_name": process},
		fields=["name", "is_active"],
		order_by="is_active desc",
		limit=2,
	)
	return maps[0].name if maps and (maps[0].is_active or len(maps) == 1) else ""
'''

REQUEST = '\trequest = next((strip_html(text) for text in texts if text and not confirmation_reply(text)), "")\n'
REQUEST_BY_LINE = r'''	import re

	newest = next((text for text in texts if text and not confirmation_reply(text)), "")
	request = "\n".join(strip_html(line) for line in re.split(r"\n|<br\s*/?>|</(?:p|li|div)>", newest))
'''

SENTENCES = r'''	sentences = re.split(r"(?<=[.!?])\s+", request)
'''
SENTENCES_AND_LINES = r'''	sentences = re.split(r"(?<=[.!?])\s+|\n+", request)
'''

LINKS = "	return bool(_other_maps().search(text) and _link_words().search(text) and not _draw_words().search(text))\n"
LINKS_WHEN_ASKED = r'''	import re

	ask = r"(?:^|,)\s*(?:(?:please|can you|could you)\s+)?(?:please|check|review|verify|update|compare|find|list|show|do|does|are|is|which|what)\b"
	asked = any(
		_other_maps().search(s) and re.search(ask, s.strip(), re.I) for s in re.split(r"[.!?\n]+", text)
	)
	return bool(asked and _link_words().search(text) and not _draw_words().search(text))
'''

CONTEXT_EDITS = (
	(LINT_VERB, LINT_VERB_OPENS_A_SENTENCE),
	(ACTIVE_MAP, ACTIVE_OR_ONLY_MAP),
	(REQUEST, REQUEST_BY_LINE),
)
SENTENCE_EDITS = ((SENTENCES, SENTENCES_AND_LINES),)
REPLY_EDITS = ((LINKS, LINKS_WHEN_ASKED),)


def execute():
	if frappe.db.exists("Server Script", CONTEXT):
		apply_edits("Server Script", CONTEXT, "script", CONTEXT_EDITS, "active or only map")
		# Only a script that also weighs the other sentences of a request splits it into them.
		if SENTENCES in frappe.db.get_value("Server Script", CONTEXT, "script"):
			apply_edits("Server Script", CONTEXT, "script", SENTENCE_EDITS, SENTENCES_AND_LINES)
	if frappe.db.exists("Server Script", REPLIES):
		apply_edits("Server Script", REPLIES, "script", REPLY_EDITS, "asked = any(")
