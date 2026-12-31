# Copyright (c) 2026, one-fm and contributors
"""ProsAlly explains the open diagram, and says so when it cannot read it."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_confirms_executable_or_not import add_eval_case
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

FUNCTIONS = "prosally_explain_reply.py"
TOOL = "ProsAlly \u2013 Tool Classify Intent v2"

OLD = r"""        elif current_xml.strip():
            _ir = _xml_lib.xml_to_ir(current_xml)
            _about = json.dumps(_ir) if _ir else current_xml[:60000]
            _answer = _ctx_lib.complete_sub_prompt(_cfg, "explainer", "Process: " + (process_name or "") + "\n\nThe diagram as IR JSON:\n" + _about + "\n\nConversation so far:\n" + _hist + "\n\nQuestion: " + message)
        else:
            _answer = frappe._("There is no diagram yet, so there is nothing to explain. Describe the process and I can draw it.")
"""
NEW = r"""        else:
            _answer, _about = _stage_lib.explain_about(current_xml, turn.get("diagram_name", ""), _xml_lib.xml_to_ir)
            if _about:
                _answer = _ctx_lib.complete_sub_prompt(_cfg, "explainer", "Process: " + (process_name or "") + "\n\nThe diagram:\n" + _about + "\n\nConversation so far:\n" + _hist + "\n\nQuestion: " + message)
"""

QUESTION = "Does this diagram show a time limit for reviewers?"
REVIEW_MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d">'
	'<bpmn:process id="p"><bpmn:userTask id="review" name="Review loan application"/></bpmn:process>'
	"</bpmn:definitions>"
)
CASES = (
	{
		"title": "A question about the open diagram is answered from that diagram",
		"input_user_prompt": QUESTION,
		"context": {"current_xml": REVIEW_MAP, "diagram_name": "Loan Management"},
		"regex": "(?i)review loan application",
	},
	{
		"title": "A question on an empty canvas says there is no diagram yet",
		"input_user_prompt": QUESTION,
		"regex": "(?i)no diagram",
	},
)


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	functions = (DATA / FUNCTIONS).read_text().lstrip()
	anchor = "def _squash("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Stage Replies",
		"script",
		((anchor, functions + anchor),),
		"def explain_about(",
	)
	apply_edits("Server Script", TOOL, "script", ((OLD, NEW),), "explain_about(")
	for case in CASES:
		add_eval_case(case)
