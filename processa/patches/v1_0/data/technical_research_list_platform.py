# Technical Research Agent - Tool List Platform. The AI Agent Configurations, BPMN Connectors or AI Skills on this site.
# ruff: noqa: F821


def _main(frappe, _, task_data, result):
	MAX_ROWS = 500
	KINDS = ("agents", "connectors", "skills")

	kind = str(task_data.get("kind") or "").strip().lower()
	if kind not in KINDS:
		result["error"] = _("Kind must be one of: {0}.").format(", ".join(KINDS))
	elif kind == "agents":
		result["agents"] = frappe.get_list(
			"AI Agent Configuration",
			fields=["name", "description", "agent_type", "lifecycle_status", "enabled", "process_model"],
			order_by="name",
			limit_page_length=MAX_ROWS,
		)
	elif kind == "skills":
		result["skills"] = frappe.get_list(
			"AI Skill",
			fields=["skill_name", "status", "tier", "description"],
			order_by="skill_name",
			limit_page_length=MAX_ROWS,
		)
	else:
		connectors = frappe.get_list(
			"BPMN Connector",
			fields=["name", "label", "description", "enabled"],
			order_by="name",
			limit_page_length=MAX_ROWS,
		)
		operations = frappe.get_list(
			"BPMN Connector Operation",
			fields=["connector", "operation_id"],
			order_by="connector, sort_order",
			limit_page_length=0,
		)
		for connector in connectors:
			connector["operations"] = [
				row.operation_id for row in operations if row.connector == connector.name
			]
		result["connectors"] = connectors


_main(frappe, _, task_data, result)
