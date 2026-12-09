"""Load a process map fetched from the BA site into this (sandbox) site: save the map, import the records it references, and point every
agent at the sandbox's own stub model so nothing refers to a provider or key the sandbox lacks."""

import json

import frappe

from processa.agents_sandbox import baseline


def repoint(config: dict) -> dict:
	"""The config with each agent configuration set to the sandbox model, in Draft, so no provider credential is needed."""
	for record in config.get("agent_configurations") or []:
		record.update({"ai_provider": baseline.PROVIDER, "ai_model": baseline.MODEL, "lifecycle_status": "Draft"})
	return config


def load(payload: dict) -> dict:
	"""Save the map under the sandbox's test Process, then import its records; what was created, skipped and refused comes back."""
	from processa.api.config_export_import import import_bpmn_config
	from processa.api.process_maps import import_bpmn

	if not (payload.get("xml") and isinstance(payload.get("config"), dict)):
		return {"error": "xml and config are required."}
	saved = import_bpmn(payload["xml"], payload.get("title"), baseline.PROCESS) or {}
	name = saved.get("name") or saved.get("model_name")
	imported = import_bpmn_config(json.dumps(repoint(payload["config"])), name) or {}
	frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit -- the tool is one request; what it loaded must outlive it
	return {
		"model": name,
		"created": imported.get("created", []),
		"skipped": imported.get("skipped", []),
		"needs_confirmation": [{"name": r.get("name"), "type": r.get("type")} for r in imported.get("needs_confirmation", [])],
		"failed": imported.get("failed", []),
	}
