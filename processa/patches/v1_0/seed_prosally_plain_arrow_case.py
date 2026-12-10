# Copyright (c) 2026, one-fm and contributors
"""Seeds the Employee Resignation Creation brief into ProsAlly - Baseline: no filler labels, no named merge gateways.

Idempotent by suite and case title.
"""

import json

import frappe

from processa.patches.v1_0.seed_lucrusher_eval_suite import tool_call
from processa.patches.v1_0.seed_prosally_baseline_suite import AGENT_ID, SHAPE

SUITE_TITLE_LIKE = "%Baseline%"
TITLE = "A non-executable resignation guide has unlabelled plain arrows and unnamed merge gateways"

PROMPT = (
	"Draw how an employee creates a Resignation record, as a guide people follow, not one the system runs. "
	"The lanes are Employee and HR Officer. The employee opens the Resignation form from the mobile app or "
	"from the desk, fills it and saves it. The HR Officer reviews the record and confirms it."
)
CONFIRMATION = (
	"I'll draw the Employee Resignation Creation guide from scratch as a guide people follow, "
	"with the lanes Employee and HR Officer. Shall I go ahead?"
)

NO_FILLER_LABEL = r'^(?![\s\S]*<bpmn:sequenceFlow[^>]*name="(?:Begin|Proceed|Saved|Submitted|Done|Decided)")'
NO_NAMED_MERGE = r'^(?![\s\S]*<bpmn:(?:exclusive|parallel)Gateway[^>]*name="[^"]*(?: join| Join| Split| Fork)")'

ASSERTIONS = [
	{"assertion_type": "tool_calls", "value": "IN_ORDER"},
	*[
		{
			"assertion_type": "tool_artifact",
			"value": json.dumps({"tool": "generate_process", "path": "bpmn_xml", "matcher": "regex", "expected": expected}),
		}
		for expected in (NO_FILLER_LABEL, NO_NAMED_MERGE)
	],
]
TRACE = [tool_call(1, "classify_intent"), tool_call(2, "generate_process")]


def execute():
	agent, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	suite = agent and frappe.db.get_value(
		"AI Eval Suite", {"agent_configuration": agent, "title": ["like", SUITE_TITLE_LIKE]}, "name"
	)
	if not suite:
		return
	existing = frappe.db.get_value("AI Eval Case", {"suite": suite, "title": TITLE}, "name")
	case = frappe.get_doc("AI Eval Case", existing) if existing else frappe.new_doc("AI Eval Case")
	case.suite = suite
	case.title = TITLE
	case.case_type = "Trajectory"
	case.process_model = process_model
	case.bpmn_id = SHAPE
	case.input_user_prompt = "Yes, proceed"
	case.input_context = json.dumps(
		{
			"conversation_messages": [
				{"message_type": "User", "text": PROMPT},
				{
					"message_type": "Bot",
					"text": CONFIRMATION,
					"metadata": {"intent": "CONFIRM", "agent_result": {"action_intent": "GENERATE_NEW"}},
				},
			]
		}
	)
	case.set("assertions", ASSERTIONS)
	case.set("expected_tool_calls", TRACE)
	if existing:
		case.save(ignore_permissions=True)  # patch: seeded eval case
	else:
		case.insert(ignore_permissions=True)  # patch: seeded eval case
