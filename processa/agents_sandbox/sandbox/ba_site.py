"""Read a process map and the records it needs from the BA site, through the 'ba_site' connector (base URL and a read-only API key set
by hand on that connector). Only three read operations exist on it, so this cannot change anything on the BA site."""

import frappe

from processa.processa_connectors import manifest
from processa.processa_connectors.operations import http

CONNECTOR = "ba_site"
MAX_BYTES = 2_000_000


def use_staging_models(config: dict) -> dict:
	"""The config with each agent's model replaced by the model the same agent (same agent_id) has on this site, so the sandbox asks the
	model proxy for a model this site knows and the proxy's own allowed-in-sandbox check decides. An agent this site lacks, has twice or
	has no model for keeps the BA site's model name. Nothing is created or changed on either site."""
	records = [r for r in config.get("agent_configurations") or [] if r.get("agent_id")]
	if not records:
		return config
	twins = {}
	for row in frappe.get_all("AI Agent Configuration", filters={"agent_id": ["in", [r["agent_id"] for r in records]]}, fields=["agent_id", "ai_model"]):
		twins.setdefault(row.agent_id, []).append(row.ai_model)
	for record in records:
		models = twins.get(record["agent_id"]) or []
		if len(models) == 1 and models[0]:
			record["ai_model"] = models[0]
	return config


class BASiteError(Exception):
	"""The map could not be fetched; the message is for the agent."""


def _call(operation: str, params: dict) -> dict:
	spec = manifest.get_execution_spec(CONNECTOR, operation)
	if not spec:
		raise BASiteError("The ba_site connector is not set up here.")
	try:
		return http.execute(spec, params, {})
	except http.ConnectorHTTPError as error:
		raise BASiteError(f"The BA site did not answer {operation}: {str(error)[:300]}") from None


def fetch(process_id: str) -> dict:
	"""{title, process_id, xml, config} for the map with this process id: the XML, and the export of the scripts, workflow states,
	agent records and script approvals it references."""
	process_id = (process_id or "").strip()
	if not process_id:
		raise BASiteError("process_id is required.")
	model = (_call("find_map", {"process_id": process_id}).get("model") or {}).get("name")
	if not model:
		raise BASiteError(f"The BA site has no map with process id {process_id}.")
	read = _call("read_map", {"name": model})
	if not read.get("xml"):
		raise BASiteError(f"The map {model} has no XML.")
	config = _call("export_config", {"xml": read["xml"], "name": model}).get("config")
	if not isinstance(config, dict):
		raise BASiteError("The BA site's export had no content.")
	config = use_staging_models(config)
	found = {"title": read.get("title") or model, "process_id": read.get("process_id") or process_id, "xml": read["xml"], "config": config}
	if len(read["xml"]) + len(str(config)) > MAX_BYTES:
		raise BASiteError("The map and its records are too large to load.")
	return found
