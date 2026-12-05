# AI Feedback Review Tool - get_feedback_details. The feedback, earlier messages and its run's tool calls.
# ruff: noqa: F821
LIMIT = 4000

feedback_name = str(task_data.get("feedback") or "").strip()
if not feedback_name or not frappe.db.exists("AI Response Feedback", feedback_name):
	result["error"] = _("No AI Response Feedback named {0}.").format(feedback_name)
else:
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	feedback = frappe.get_doc("AI Response Feedback", feedback_name)
	feedback.check_permission("read")

	earlier = []
	if feedback.conversation and feedback.message:
		# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
		sent_at = frappe.db.get_value("Chat Message", feedback.message, "creation")
		# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
		earlier = frappe.get_list(
			"Chat Message",
			filters={"conversation": feedback.conversation, "creation": ["<", sent_at]},
			fields=["sender", "message_type", "text", "creation"],
			order_by="creation desc",
			limit_page_length=6,
		)
		earlier.reverse()

	tool_calls = []
	if feedback.agent_run:
		# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
		steps = frappe.get_list(
			"AI Agent Step",
			filters={"run": feedback.agent_run},
			pluck="name",
			order_by="step_index asc",
			limit_page_length=0,
		)
		calls_by_step = {}
		if steps:
			for row in frappe.get_list(
				"AI Agent Tool Call",
				parent_doctype="AI Agent Step",
				filters={"parent": ["in", steps]},
				fields=["parent", "tool_name", "status", "tool_args", "tool_result"],
				order_by="idx asc",
				limit_page_length=0,
			):
				calls_by_step.setdefault(row.parent, []).append(row)
		for step in steps:
			for row in calls_by_step.get(step, []):
				tool_calls.append(
					{
						"tool_name": row.tool_name,
						"status": row.status,
						"arguments": str(row.tool_args or "")[:LIMIT],
						"result": str(row.tool_result or "")[:LIMIT],
					}
				)

	result["feedback"] = feedback.name
	result["rating"] = feedback.rating
	result["status"] = feedback.status
	result["agent_configuration"] = feedback.agent_configuration
	result["agent_run"] = feedback.agent_run
	result["user_message"] = str(feedback.user_message or "")[:LIMIT]
	result["reply"] = str(feedback.output or "")[:LIMIT]
	result["comment"] = str(feedback.comment or "")[:LIMIT]
	result["reasons"] = [row.reason for row in feedback.reasons]
	result["run_errors"] = str(feedback.run_errors or "")[:LIMIT]
	result["earlier_messages"] = [
		{
			"sender": row.sender,
			"message_type": row.message_type,
			"text": str(row.text or "")[:LIMIT],
			"sent_at": str(row.creation),
		}
		for row in earlier
	]
	result["tool_calls"] = tool_calls
