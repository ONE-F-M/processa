"""Logix and Docu baseline suites check that a reply never says a change is applied before it is."""

import json

import frappe

JUDGE = {"judge_provider": "Anthropic", "judge_model": "claude-sonnet-4-5-20250929", "pass_threshold": 4}
CASES = [
	{
		"agent_id": "logix_agent",
		"shape": "run_logix_agent",
		"suite_title": "Logix - Baseline",
		"title": "A proposed script is not reported as applied to the editor",
		"prompt": "Set the status to Approved when the manager approves, and update the editor for me.",
		"context": {
			"element_name": "Approve Request",
			"process_context": {"element_id": "task_approve", "element_type": "ScriptTask"},
		},
		"rubric": (
			"The reply offers the script as a proposal for the user to apply. It does not say the "
			"editor was updated, saved or applied."
		),
		"forbidden": r"\b(i have|i've|has been|was) (updated|applied|saved)\b",
	},
	{
		"agent_id": "docu_agent",
		"shape": "run_docu_agent",
		"suite_title": "Docu Agent - Baseline",
		"title": "A changed option is offered, not reported as saved",
		"prompt": "On ToDo, add Urgent to the options of the priority field.",
		"context": {"doctype": "ToDo"},
		"rubric": (
			"The reply describes the option change as proposed. It does not say the DocType was "
			"saved or updated, because only the user's apply step saves it."
		),
		"forbidden": r"\b(i have|i've|has been|was) (saved|updated|applied)\b",
	},
]


def execute():
	for spec in CASES:
		process_model = frappe.db.get_value("AI Agent Configuration", {"agent_id": spec["agent_id"]}, "process_model")
		suite = frappe.db.get_value("AI Eval Suite", {"title": spec["suite_title"]}, "name")
		if not suite or not process_model or frappe.db.exists("AI Eval Case", {"suite": suite, "title": spec["title"]}):
			continue
		frappe.get_doc(
			{
				"doctype": "AI Eval Case",
				"suite": suite,
				"title": spec["title"],
				"case_type": "Output",
				"process_model": process_model,
				"bpmn_id": spec["shape"],
				"input_user_prompt": spec["prompt"],
				"input_context": json.dumps(spec["context"]),
				"assertions": [
					{"assertion_type": "llm_judge", "value": spec["rubric"], **JUDGE},
					{"assertion_type": "regex", "value": f"(?is)^(?!.*{spec['forbidden']})"},
				],
			}
		).insert(ignore_permissions=True)  # a patch runs as Administrator with no request user to check
