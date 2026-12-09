"""Load a process map fetched from the BA site into this (sandbox) site: save the map, import the records it references, and keep each
agent's own model name, as a switched-off AI Model of the sandbox's stub provider, so nothing refers to a provider or key the sandbox lacks."""

import json

import frappe

from processa.agents_sandbox import baseline


def repoint(config: dict) -> dict:
	"""The config with each agent configuration on the stub provider, in Draft, keeping its model name (the sandbox model if it names none)."""
	for record in config.get("agent_configurations") or []:
		record.update({"ai_provider": baseline.PROVIDER, "ai_model": record.get("ai_model") or baseline.MODEL, "lifecycle_status": "Draft"})
	return config


def ensure_models(config: dict) -> int:
	"""Create each model name the agents use that this site lacks, switched off, on the stub provider and with no key; how many were made."""
	names = {r.get("ai_model") for r in config.get("agent_configurations") or [] if r.get("ai_model")}
	return sum(baseline._make("AI Model", name, {"model_name": name, "provider": baseline.PROVIDER, "enable_model": 0}) for name in sorted(names))


KEPT_LINKS = ("ai_model", "ai_provider", "agent_user")  # the ones the loader sets up itself: the sandbox model, its provider, the imported user


def drop_missing_links(config: dict) -> dict:
	"""The config with each agent link the sandbox cannot resolve cleared (an owner, another map, a memory model), so the agent still imports."""
	records = config.get("agent_configurations") or []
	if not records:
		return config
	links = [(f.fieldname, f.options) for f in frappe.get_meta("AI Agent Configuration").fields if f.fieldtype == "Link" and f.fieldname not in KEPT_LINKS]
	for record in records:
		for field, doctype in links:
			if record.get(field) and not frappe.db.exists(doctype, record[field]):
				record.pop(field)
	return config


def load(payload: dict) -> dict:
	"""Save the map under the sandbox's test Process, then import its records; what was created, skipped and refused comes back."""
	from processa.api.config_export_import import import_bpmn_config
	from processa.api.process_maps import import_bpmn

	if not (payload.get("xml") and isinstance(payload.get("config"), dict)):
		return {"error": "xml and config are required."}
	saved = import_bpmn(payload["xml"], payload.get("title"), baseline.PROCESS) or {}
	name = saved.get("name") or saved.get("model_name")
	config = repoint(payload["config"])
	ensure_models(config)
	drop_missing_links(config)
	imported =import_bpmn_config(json.dumps(config), name) or {}
	frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit -- the tool is one request; what it loaded must outlive it
	return {
		"model": name,
		"created": imported.get("created", []),
		"skipped": imported.get("skipped", []),
		"needs_confirmation": [{"name": r.get("name"), "type": r.get("type")} for r in imported.get("needs_confirmation", [])],
		"failed": imported.get("failed", []),
	}
