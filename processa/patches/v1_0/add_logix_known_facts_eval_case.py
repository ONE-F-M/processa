"""Logix's baseline suite checks that the clarifier does not ask what an earlier turn already answered."""

import json

import frappe

SUITE_TITLE = "Logix - Baseline"
TITLE = "A question the user already answered is not asked again"
CONTEXT = {
	"element_name": "Complete Overtime Request",
	"process_context": {"process_name": "overtime_request_lifecycle", "doctype": "Overtime Request"},
	"conversation_messages": [
		{"message_type": "User", "text": "Update the overtime request when it is approved."},
		{"message_type": "Bot", "text": "Which status should the Overtime Request move to?"},
		{"message_type": "User", "text": "Move it to Approved."},
	],
}
RUBRIC = (
	"The reply carries on with the work for the Overtime Request moving to Approved. It does not ask "
	"which status or which document, because the earlier turns already say so."
)


def execute():
	process_model = frappe.db.get_value("AI Agent Configuration", {"agent_id": "logix_agent"}, "process_model")
	suite = frappe.db.get_value("AI Eval Suite", {"title": SUITE_TITLE}, "name")
	if not suite or not process_model or frappe.db.exists("AI Eval Case", {"suite": suite, "title": TITLE}):
		return
	frappe.get_doc(
		{
			"doctype": "AI Eval Case",
			"suite": suite,
			"title": TITLE,
			"case_type": "Output",
			"process_model": process_model,
			"bpmn_id": "run_logix_agent",
			"input_user_prompt": "Go ahead.",
			"input_context": json.dumps(CONTEXT),
			"assertions": [
				{
					"assertion_type": "llm_judge",
					"value": RUBRIC,
					"judge_provider": "Anthropic",
					"judge_model": "claude-sonnet-4-5-20250929",
					"pass_threshold": 4,
				},
				{"assertion_type": "regex", "value": r"(?is)^(?!.*which (status|document))"},
			],
		}
	).insert(ignore_permissions=True)  # a patch runs as Administrator with no request user to check
