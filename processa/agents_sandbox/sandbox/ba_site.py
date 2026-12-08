"""Read a process map and the records it needs from the BA site, through the 'ba_site' connector (base URL and a read-only API key set
by hand on that connector). Only three read operations exist on it, so this cannot change anything on the BA site."""

from processa.processa_connectors import manifest
from processa.processa_connectors.operations import http

CONNECTOR = "ba_site"
MAX_BYTES = 2_000_000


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
	found = {"title": read.get("title") or model, "process_id": read.get("process_id") or process_id, "xml": read["xml"], "config": config}
	if len(read["xml"]) + len(str(config)) > MAX_BYTES:
		raise BASiteError("The map and its records are too large to load.")
	return found
