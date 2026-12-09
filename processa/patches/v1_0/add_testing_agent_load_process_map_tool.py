"""The Testing Agent can load a process map from the BA site into the sandbox site: the read-only 'ba_site' connector (base URL and API
key are entered by hand), the Sandbox Tool script, and a prompt step."""

import frappe

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME, add_script_tool

from processa.patches.v1_0.add_testing_agent_sandbox_tools import HEADER, NEEDS_BRIEF

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5e. The sandbox site has no process maps of its own. For a criterion about a process map or an agent in one, call"
	" load_process_map with the map's process_id: it fetches the map and the scripts, states and agents it references from the BA site"
	" and loads them, with every agent pointed at the sandbox model. Call it once per run, before the test that uses the map."
)
SCRIPT_NAME = "Sandbox Tool: Load Process Map"
_MAP = "/api/method/processa.api."
_RECORD = {"name": "{{ params.name }}"}


def _field(name, label, help_text):
	return {"name": name, "label": label, "type": "String", "required": True, "help": help_text}


CONNECTOR_MANIFEST = {
	"connectorId": "ba_site",
	"label": "BA site (read only)",
	"description": "Reads process maps and what they reference from the BA site. Set the Base URL to the BA site and the Auth Secret to"
	" 'token <api key>:<api secret>' of a user who can only read maps. The sandbox tool load_process_map uses it; nothing here writes.",
	"execution": {
		"type": "HTTP Request",
		"baseUrl": "https://ba-site.invalid",
		"timeout": 60,
		"auth": {"type": "API Key Header", "source": "On this connector", "headerName": "Authorization"},
	},
	"operations": [
		{
			"value": "find_map", "label": "Find a map by process id", "description": "The BPMN Process Model that owns a process id.",
			"executionType": "HTTP Request",
			"http": {"method": "GET", "url": _MAP + "process_maps.resolve_process_model_by_id",
				"query": {"process_id": "{{ params.process_id }}"}, "responseMap": {"model": "message"}},
			"fields": [_field("process_id", "Process id", "The BPMN process id.")],
		},
		{
			"value": "read_map", "label": "Read a map", "description": "A map's title, process id and XML.",
			"executionType": "HTTP Request",
			"http": {"method": "GET", "url": _MAP + "process_maps.get_process_model", "query": _RECORD,
				"responseMap": {"title": "message.title", "process_id": "message.process_id", "xml": "message.xml_content"}},
			"fields": [_field("name", "Map name", "The BPMN Process Model name.")],
		},
		{
			"value": "export_config", "label": "Export what a map references", "description": "Server scripts, workflow states, agent"
			" records and approved script approvals the map's XML references. Read only.",
			"executionType": "HTTP Request",
			"http": {"method": "POST", "url": _MAP + "config_export_import.export_bpmn_config", "contentType": "application/json",
				"body": '{"xml_content": {{ params.xml | tojson }}, "model_name": {{ params.name | tojson }}}',
				"responseMap": {"config": "message"}},
			"fields": [_field("xml", "XML", "The map's BPMN XML."), _field("name", "Map name", "The BPMN Process Model name.")],
		},
	],
}

SCRIPT = (
	"# Sandbox tool: load_process_map. Fetches a process map and what it references from the BA site, and loads it into the sandbox site\n"
	"# with every agent pointed at the sandbox model.\n"
	"from processa.agents_sandbox.sandbox.ba_site import BASiteError, fetch\n"
	"from processa.agents_sandbox.sandbox.ops import sandbox_dispatch\n\n"
	+ HEADER
	+ f"""\
process_id = (task_data.get("process_id") or "").strip()

if not (target_app and git_branch and work_item_description and run_id):
    result["error"] = {NEEDS_BRIEF}
elif not process_id:
    result["error"] = "process_id is required."
else:
    try:
        _map = fetch(process_id)
    except BASiteError as _e:
        _map = None
        result["error"] = str(_e)
    if _map:
        _dispatch = sandbox_dispatch(
            "load_process_map", target_app, git_branch, work_item_description,
            {{"run_id": run_id, "title": _map["title"], "xml": _map["xml"], "config": _map["config"]}}, context_docname,
            bpmn_id=bpmn_id, instance=instance
        )
        if not _dispatch.get("ok"):
            result["error"] = _dispatch.get("error")
        else:
            result.update(_dispatch["response"])
"""
)


MAP_TOOL = {
	"tool_id": "load_process_map", "name": "Load a process map from the BA site", "script": SCRIPT_NAME,
	"description": "Fetch a process map and the scripts, states and agents it references from the BA site and load them into the sandbox "
	"site, with every agent pointed at the sandbox model. Call it once per run, before the test that uses the map.",
	"properties": {"process_id": {"type": "string", "description": "The BPMN process id of the map on the BA site."}},
	"required": ["process_id"],
}


def map_xml(xml):
	"""The map XML with the load_process_map tool on its Tools box, or None when it is already there or the map is not the expected one."""
	return add_script_tool(xml, **MAP_TOOL)


def patched(prompt):
	"""The prompt with step 5e added before step 6, or None when it is not the text this expects."""
	if not prompt or STEP in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


def execute():
	from processa.processa_connectors.seed import import_manifest

	import_manifest(CONNECTOR_MANIFEST, overwrite=False)
	if frappe.db.exists("Server Script", SCRIPT_NAME):
		frappe.db.set_value("Server Script", SCRIPT_NAME, "script", SCRIPT)
	else:
		frappe.get_doc({
			"doctype": "Server Script", "name": SCRIPT_NAME, "script_type": "API", "allow_guest": 0, "disabled": 0, "script": SCRIPT,
		}).insert(ignore_permissions=True)  # patch, no user session
	for name in AGENTS:
		if frappe.db.exists("AI Agent Configuration", name):
			doc = frappe.get_doc("AI Agent Configuration", name)
			if new := patched(doc.system_prompt):
				doc.system_prompt = new
				doc.flags.ignore_validate_update_after_submit = True
				doc.save(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Process Model", MAP_NAME) and (new := map_xml(frappe.db.get_value("BPMN Process Model", MAP_NAME, "bpmn_xml"))):
		frappe.db.set_value("BPMN Process Model", MAP_NAME, "bpmn_xml", new)
