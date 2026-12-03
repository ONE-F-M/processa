"""The Processa records every sandbox site starts with, so a change can be run against a process, a model and an agent.

The sandbox image calls ensure() once when it is baked (the agent-sandbox repo's baseline_site.py). Each record is created only when
it is missing, so a second call creates nothing. The names below are the one place the seeded records are named; the Testing
Agent's prompt (patches/v1_0/testing_agent_knows_the_sandbox_baseline.py) reads them from here.

There is no real model: the AI Model is switched off, has a made-up provider and no key, and the agent stays in Draft. In Draft the
on-save credential check (revalidate_credentials_on_save) does not run, so the agent is not parked in Needs Attention. SANDBOX_MODEL_STUB
(agent_runtime/llm_stub.py) answers any model call with a fixed reply."""

import frappe

PROCESS = "Sandbox Test Process"
PROVIDER = "Sandbox Stub Provider"
MODEL = "Sandbox Stub Model"
AGENT_NAME = "Sandbox Test Agent"
AGENT_ID = "sandbox_test_agent"
PROCESS_ROLE = "System Manager"


def _make(doctype: str, name: str, fields: dict) -> int:
	"""Insert the record unless it exists; 1 if created. A refusal names the DocType and the controller's own message."""
	if frappe.db.exists(doctype, name):
		return 0
	try:
		frappe.get_doc({"doctype": doctype, **fields}).insert(ignore_permissions=True)  # bake-time seed, no user session
	except frappe.ValidationError as exc:
		# Not worked around: the rule that refused is the finding (for AI Model, which of provider / key / probe).
		raise RuntimeError(f"{doctype} {name} was refused by its controller: {exc}") from exc
	return 1


def ensure(owner: str = "Administrator") -> int:
	"""Create what is missing and return how many records were created."""
	made = _make("Process", PROCESS, {
		"process_name": PROCESS, "description": "A test process the sandbox starts with.", "process_owner": owner,
		"roles": [{"role": PROCESS_ROLE}],
	})
	made += _make("AI Provider", PROVIDER, {"provider": PROVIDER})
	made += _make("AI Model", MODEL, {"model_name": MODEL, "provider": PROVIDER, "enable_model": 0})
	made += _make("AI Agent Configuration", AGENT_NAME, {
		"agent_name": AGENT_NAME, "agent_id": AGENT_ID, "agent_framework": "Direct API", "agent_type": "Background",
		"ai_model": MODEL, "lifecycle_status": "Draft", "enabled": 1,
	})
	return made


def missing() -> list:
	records = [("Process", PROCESS), ("AI Provider", PROVIDER), ("AI Model", MODEL), ("AI Agent Configuration", AGENT_NAME)]
	return [f"{d} {n}" for d, n in records if not frappe.db.exists(d, n)]


def revalidation_result() -> dict:
	"""What the save-time check finds on the seeded agent, without a provider call: whether it passes, why not, and its lifecycle status.
	A Live agent with these errors would be parked in Needs Attention; the Draft agent is left alone."""
	from processa.ai_agent_registry.provisioning.agent_provisioning import validate_agent_config

	result = validate_agent_config(AGENT_NAME, test_provider=False, require_prompt=False)
	status = frappe.db.get_value("AI Agent Configuration", AGENT_NAME, "lifecycle_status")
	return {"passes": result["ok"], "errors": result["errors"], "lifecycle_status": status}
