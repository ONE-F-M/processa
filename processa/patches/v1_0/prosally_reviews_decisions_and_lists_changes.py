"""ProsAlly checks the decisions on a map, lists the changes it made, says what it can do and never draws on request.

Refreshes the two reply libraries from their data files, edits the live Classify Intent script and the
intent_classifier and explainer sub-prompts by anchor, and seeds four Baseline cases on a site that has the suite
and the library. Text that already has its marker is left alone, and a second run changes nothing.
"""

import json
from pathlib import Path

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_relayouts_and_compares import AGENT_ID, SCRIPT
from processa.patches.v1_0.seed_prosally_baseline_suite import BASE_ASSERTIONS, SHAPE, SUITE_TITLE
from processa.patches.v1_0.seed_prosally_route_and_constraint_cases import MAP_XML, _calls

LIBRARIES = {
	"ProsAlly: Lib Replies": "prosally_lib_replies.py",
	"ProsAlly: Lib Stage Replies": "prosally_lib_stage_replies.py",
}
DECISIONS_XML = json.loads((Path(__file__).parent / "data" / "prosally_decisions_map.json").read_text())["current_xml"]

_GUARD_TAIL = (
	'if _wi_replies.asks_for_no_drawing(_wi_text):\n'
	'    _wi_xml = (turn.get("current_xml") or "").strip()\n'
	"    _wi_ir = _wi_map.xml_to_ir(_wi_xml) if _wi_xml else None\n"
	'    _wi_cfg = get_agent_config("prosally_agent") or {}\n'
	'    _wi_cfg.setdefault("agent_id", "prosally_agent")\n'
	'    _wi_system = ((_wi_cfg.get("sub_prompts") or {}).get("explainer") or {}).get("prompt") or ""\n'
	"    _wi_lines = []\n"
	'    for _wi_entry in (turn.get("chat_history") or [])[-10:]:\n'
	'        _wi_said = (_wi_entry.get("content") or "").strip()\n'
	"        if _wi_said:\n"
	'            _wi_who = "User" if (_wi_entry.get("role") or _wi_entry.get("type", "user")) == "user" else "ProsAlly"\n'
	'            _wi_lines.append(_wi_who + ": " + _wi_said)\n'
	'    _wi_user = "Diagram:\\n" + json.dumps(_wi_ir) + "\\n\\nConversation so far:\\n" + "\\n".join(_wi_lines)\n'
	'    _wi_user = _wi_user + "\\n\\nQuestion: " + _wi_text\n'
	'    _wi_answer = ""\n'
	"    if _wi_ir:\n"
	"        _wi_reply = run_sync(get_llm_adapter_from_settings(_wi_cfg).complete(system=_wi_system, user=_wi_user))\n"
	'        _wi_answer = (_wi_reply.text or "").strip()\n'
	"    _wi_output = _wi_replies.no_drawing_output(_wi_answer, bool(_wi_ir))\n"
	'    update_turn(context_docname, intent="EXPLAIN", confirmed=False, output=_wi_output, done=True)\n'
	'    result["intent"] = "EXPLAIN"\n'
	'    result["next"] = "finalize"\n'
	"elif _wi_replies.asks_for_changes_made(_wi_text):\n"
	'    _wi_output = _wi_replies.changes_made_output(turn.get("chat_history") or [])\n'
	'    update_turn(context_docname, intent="EXPLAIN", confirmed=False, output=_wi_output, done=True)\n'
	'    result["intent"] = "EXPLAIN"\n'
	'    result["next"] = "finalize"\n'
)
_GUARD_HEAD = (
	'\n_wi_replies = import_script("ProsAlly: Lib Replies")\n'
	'_wi_stage = import_script("ProsAlly: Lib Stage Replies")\n'
	'_wi_map = import_script("ProsAlly: Lib Map XML")\n'
	'_wi_text = turn.get("user_text") or ""\n'
)
_BRANCHES = (
	'    elif intent == "REVIEW":\n'
	'        _wi_xml = (current_xml or "").strip()\n'
	"        _wi_ir = _wi_map.xml_to_ir(_wi_xml) if _wi_xml else None\n"
	"        update_turn(context_docname, output=_wi_stage.review_output(_wi_ir, message), done=True)\n"
	'        result["next"] = "finalize"\n'
	'    elif intent == "CAPABILITY":\n'
	"        update_turn(context_docname, output=_wi_replies.capability_output(), done=True)\n"
	'        result["next"] = "finalize"\n'
)

# Each edit is a tuple of (anchor, replacement) alternatives; the first anchor found exactly once is used.
SCRIPT_EDITS = (
	(
		(
			'\nif confirmed == "RELAYOUT":\n',
			_GUARD_HEAD + _GUARD_TAIL + 'elif confirmed == "RELAYOUT":\n',
		),
		(
			"\nif confirmed in _ACTION_INTENTS:\n",
			_GUARD_HEAD + _GUARD_TAIL + "elif confirmed in _ACTION_INTENTS:\n",
		),
	),
	(
		(
			"if intent not in (_ACTION_INTENTS | _NEEDS_CLARIFICATION | ",
			'if intent not in (_ACTION_INTENTS | _NEEDS_CLARIFICATION | frozenset({"REVIEW", "CAPABILITY"}) | ',
		),
	),
	(
		('    elif intent == "COMPARE":\n', _BRANCHES + '    elif intent == "COMPARE":\n'),
		('    elif intent == "IRRELEVANT":\n', _BRANCHES + '    elif intent == "IRRELEVANT":\n'),
	),
)
SCRIPT_MARKER = "asks_for_no_drawing"

CLASSIFIER_EDITS = (
	(
		(
			"- Anything outside process modelling scope is IRRELEVANT.\n",
			"- CRITICAL: When the user asks to check, verify or review the decisions on the diagram (their conditions, "
			"default path or path labels) and asks for no change, classify as REVIEW, not MODIFY_EXISTING or "
			"AMBIGUOUS. Leave summary and question empty.\n"
			'- CRITICAL: When the user asks what you can do, what you can help with or what you are able to do, '
			"classify as CAPABILITY, never IRRELEVANT. Leave summary and question empty.\n"
			'- CRITICAL: When the user asks what changes you made, classify as EXPLAIN, not MODIFY_EXISTING.\n'
			'- CRITICAL: When the user says not to draw ("do not make a drawing", "output in text") and asks about '
			"the diagram, classify as EXPLAIN, even when the message also names a change.\n"
			"- Anything outside process modelling scope is IRRELEVANT.\n",
		),
	),
	(("|AMBIGUOUS|INCOMPLETE|IRRELEVANT", "|REVIEW|CAPABILITY|AMBIGUOUS|INCOMPLETE|IRRELEVANT"),),
)
CLASSIFIER_MARKER = "classify as REVIEW"

EXPLAINER_ADDITION = (
	"\n\nWhen the question starts with Findings:, those lines are the decisions that were checked, one per "
	"decision. Say in one plain sentence per decision whether it looks complete, or the first thing to fix. Do "
	"not add a decision that is not listed and do not change the diagram. When the person asked for text and not "
	"a drawing, answer in words only."
)
EXPLAINER_MARKER = "starts with Findings:"

LAST_MODIFY = (
	"Done. I changed the conditions.\n\nWhat changed:\n"
	'- Set the condition on the path "Approved" to ${approved == true}\n'
	'- Set the condition on the path "Rejected" to ${approved == false}\n'
)


def _modify_reply_history():
	return {
		"conversation_messages": [
			{"message_type": "User", "text": "Set the conditions on the Request approved? decision."},
			{
				"message_type": "Bot",
				"text": LAST_MODIFY,
				"metadata": {"intent": "BPMN_MODIFIED", "agent_result": {"action_intent": "MODIFY_EXISTING"}},
			},
		],
		"current_xml": DECISIONS_XML,
	}


NO_XML = r"(?is)^(?!.*<bpmn:)"
CASES = [
	{
		"title": "Check the gateways returns one finding per decision",
		"prompt": "check the gateways",
		"context": {"current_xml": DECISIONS_XML},
		"checks": [r"(?is)(?=.*Request approved\?)(?=.*Amount over limit\?)(?=.*default)", NO_XML],
	},
	{
		"title": "What are the changes you made lists the last change bullets",
		"prompt": "what are the changes you made",
		"context": _modify_reply_history(),
		"checks": [r"(?is)What changed:.*Set the condition on the path \"Approved\"", NO_XML],
	},
	{
		"title": "A request for text and not a drawing is answered in text",
		"prompt": "Output in text what each step does. Do not make a drawing.",
		"context": {"current_xml": MAP_XML},
		"checks": [r"(?i)review request", NO_XML],
	},
	{
		"title": "What can you do lists the capabilities in plain words",
		"prompt": "what can you do",
		"context": {},
		"checks": [r"(?i)tidy the layout", r"(?is)^(?!.*\b(bpmn|xml|node|gateway|element)\b)"],
	},
]


def apply_edits_any(text, edits):
	"""The text with every edit applied, or None when no anchor of an edit is found exactly once."""
	for alternatives in edits:
		for anchor, replacement in alternatives:
			if text.count(anchor) == 1:
				text = text.replace(anchor, replacement)
				break
		else:
			return None
	return text


def _refresh_libraries():
	for library, data_file in LIBRARIES.items():
		if not frappe.db.exists("Server Script", library):
			continue
		code = (DATA / data_file).read_text()
		if frappe.db.get_value("Server Script", library, "script") != code:
			frappe.db.set_value("Server Script", library, "script", code)


def _edit_script():
	if not frappe.db.exists("Server Script", SCRIPT):
		return
	doc = frappe.get_doc("Server Script", SCRIPT)
	if SCRIPT_MARKER in (doc.script or ""):
		return
	edited = apply_edits_any(doc.script or "", SCRIPT_EDITS)
	if edited is None:
		frappe.log_error(
			title="prosally_reviews_decisions_and_lists_changes: anchor not found",
			message="The Classify Intent script does not contain every expected anchor.",
		)
		return
	doc.script = edited
	doc.save(ignore_permissions=True)


def _edit_prompts(agent):
	changed = False
	for row in agent.sub_prompts:
		text = row.prompt_text or ""
		if row.sub_agent_id == "intent_classifier" and CLASSIFIER_MARKER not in text:
			edited = apply_edits_any(text, CLASSIFIER_EDITS)
			if edited is None:
				frappe.log_error(
					title="prosally_reviews_decisions_and_lists_changes: anchor not found",
					message="The intent_classifier prompt does not contain every expected anchor.",
				)
				continue
			row.prompt_text = edited
			changed = True
		elif row.sub_agent_id == "explainer" and EXPLAINER_MARKER not in text:
			row.prompt_text = text.rstrip() + EXPLAINER_ADDITION
			changed = True
	if changed:
		agent.save(ignore_permissions=True)


def _seed_cases(agent):
	process_model = agent.process_model
	suite = frappe.db.get_value("AI Eval Suite", {"agent_configuration": agent.name, "title": SUITE_TITLE}, "name")
	if not suite:
		return
	for spec in CASES:
		existing = frappe.db.get_value("AI Eval Case", {"suite": suite, "title": spec["title"]}, "name")
		case = frappe.get_doc("AI Eval Case", existing) if existing else frappe.new_doc("AI Eval Case")
		case.suite = suite
		case.title = spec["title"]
		case.case_type = "Trajectory"
		case.process_model = process_model
		case.bpmn_id = SHAPE
		case.input_user_prompt = spec["prompt"]
		case.input_context = json.dumps(spec["context"])
		case.set(
			"assertions",
			[
				*BASE_ASSERTIONS,
				{"assertion_type": "no_tool_call", "value": "generate_process, modify_process, confirm"},
				*({"assertion_type": "regex", "value": pattern} for pattern in spec["checks"]),
			],
		)
		case.set("expected_tool_calls", _calls("classify_intent"))
		if existing:
			case.save(ignore_permissions=True)  # patch: seeded eval case
		else:
			case.insert(ignore_permissions=True)  # patch: seeded eval case


def execute():
	original_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		_refresh_libraries()
		_edit_script()
		name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
		if name:
			agent = frappe.get_doc("AI Agent Configuration", name)
			_edit_prompts(agent)
			_seed_cases(agent)
	finally:
		frappe.set_user(original_user)
