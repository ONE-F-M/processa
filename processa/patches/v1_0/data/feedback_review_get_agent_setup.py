# AI Feedback Review Tool - get_agent_setup. An agent's prompts, rules, constants and map digest.
# ruff: noqa: F821
from processa.ai_agent_registry.definitions.shared.tools_process_digest import get_process_model_digest
from processa.processa_engine.maps.references import extract_bpmn_references

LIMIT = 4000

agent = str(task_data.get("agent") or "").strip()
if not agent or not frappe.db.exists("AI Agent Configuration", agent):
	result["error"] = _("No AI Agent Configuration named {0}.").format(agent)
else:
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	config = frappe.get_doc("AI Agent Configuration", agent)
	config.check_permission("read")

	digest = ""
	server_scripts = []
	agent_configurations = []
	if config.process_model:
		digest = get_process_model_digest(config.process_model)
		digest = str(digest.get("digest") or digest.get("error") or "")[:LIMIT]
		# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
		bpmn_xml = frappe.db.get_value("BPMN Process Model", config.process_model, "bpmn_xml")
		if bpmn_xml:
			references = extract_bpmn_references(bpmn_xml)
			server_scripts = sorted(references["server_scripts"])
			agent_configurations = sorted(references["agent_configurations"])

	result["agent"] = config.name
	result["system_prompt"] = str(config.system_prompt or "")[:LIMIT]
	result["sub_prompts"] = [
		{"name": row.sub_agent_name or row.sub_agent_id, "prompt": str(row.prompt_text or "")[:LIMIT]}
		for row in config.sub_prompts
	]
	result["guardrails"] = [
		{"guardrail": str(row.guardrail or "")[:LIMIT], "category": row.category, "enabled": row.enabled}
		for row in config.guardrails
	]
	result["examples"] = [
		{
			"input": str(row.input or "")[:LIMIT],
			"expected_output": str(row.expected_output or "")[:LIMIT],
			"note": str(row.note or "")[:LIMIT],
			"enabled": row.enabled,
		}
		for row in config.examples
	]
	result["constants"] = [
		{"name": row.constant_name, "value": str(row.constant_value or "")[:LIMIT]}
		for row in config.constants
	]
	result["process_model"] = config.process_model
	result["map_digest"] = digest
	result["server_scripts"] = server_scripts
	result["agent_configurations"] = agent_configurations
