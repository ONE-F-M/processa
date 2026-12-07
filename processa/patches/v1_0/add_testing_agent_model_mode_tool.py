"""The Testing Agent can ask for a live model in the sandbox (model_mode live) and go back to the stub (model_mode stub): one connector
operation, the Sandbox Tool script, and a prompt step."""

import frappe

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME, add_script_tool
from processa.patches.v1_0.add_agent_sandbox_run_tests_and_pull_request_operations import CONNECTOR
from processa.patches.v1_0.add_testing_agent_sandbox_tools import HEADER, NEEDS_BRIEF
from processa.patches.v1_0.add_testing_agent_server_method_tools import OPERATIONS as METHOD_OPERATIONS
from processa.processa_connectors.seed import import_operation

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5d. The sandbox answers every model call with one fixed reply. A criterion that needs a real model answer (a chat agent, a"
	" process map's agent) can use a live one: call model_mode with mode 'live' before the test and mode 'stub' after it. Use it only"
	" for such a criterion, and expect a call to be refused when its limit is used up; the refusal text is in the reply."
)
SCRIPT_NAME = "Sandbox Tool: Model Mode"

# The fields every sandbox operation and this run share, taken from the operation just before this one in the same family.
_FIELDS = [f for f in METHOD_OPERATIONS[0]["fields"] if f["name"] not in ("method", "kwargs", "role")]
OPERATION = {
	**{k: v for k, v in METHOD_OPERATIONS[0].items() if k in ("executionType", "handlerPath")},
	"value": "model_mode",
	"label": "Choose the sandbox model",
	"description": "Switch the sandbox site's model calls to a live model through Processa (live) or back to the fixed-reply stub (stub). "
	"Answers within the fast wait; needs the Work Item's sandbox Job session.",
	"output": {"mode": "The mode now in force"},
	"fields": [
		*_FIELDS,
		{"name": "mode", "label": "Mode", "type": "String", "required": True, "help": "live or stub."},
	],
}
SCRIPT = (
	"# Sandbox tool: model_mode. live points the site's model calls at Processa's live model proxy; stub goes back to the fixed reply.\n"
	"from processa.agents_sandbox.sandbox.ops import sandbox_dispatch\n\n"
	+ HEADER
	+ f"""\
mode = (task_data.get("mode") or "").strip().lower()

if not (target_app and git_branch and work_item_description and run_id):
    result["error"] = {NEEDS_BRIEF}
elif mode not in ("live", "stub"):
    result["error"] = "mode must be live or stub."
else:
    _dispatch = sandbox_dispatch(
        "model_mode", target_app, git_branch, work_item_description, {{"run_id": run_id, "mode": mode}}, context_docname,
        bpmn_id=bpmn_id, instance=instance
    )
    if not _dispatch.get("ok"):
        result["error"] = _dispatch.get("error")
    else:
        result.update(_dispatch["response"])
"""
)


MAP_TOOL = {
	"tool_id": "model_mode", "name": "Choose the sandbox model", "script": SCRIPT_NAME,
	"description": "Switch the sandbox site's model calls to a live model through Processa (live) or back to the fixed-reply stub (stub). "
	"Use live only for a criterion that needs a real model answer, and go back to stub after it.",
	"properties": {"mode": {"type": "string", "enum": ["live", "stub"], "description": "live or stub."}},
	"required": ["mode"],
}


def map_xml(xml):
	"""The map XML with the model_mode tool on its Tools box, or None when it is already there or the map is not the expected one."""
	return add_script_tool(xml, **MAP_TOOL)


def patched(prompt):
	"""The prompt with step 5d added before step 6, or None when it is not the text this expects."""
	if not prompt or STEP in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


def execute():
	if frappe.db.exists("Server Script", SCRIPT_NAME):
		frappe.db.set_value("Server Script", SCRIPT_NAME, "script", SCRIPT)
	else:
		frappe.get_doc({
			"doctype": "Server Script", "name": SCRIPT_NAME, "script_type": "API", "allow_guest": 0, "disabled": 0, "script": SCRIPT,
		}).insert(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Connector", CONNECTOR):
		import_operation(CONNECTOR, OPERATION, 15)
	for name in AGENTS:
		if frappe.db.exists("AI Agent Configuration", name):
			doc = frappe.get_doc("AI Agent Configuration", name)
			if new := patched(doc.system_prompt):
				doc.system_prompt = new
				doc.flags.ignore_validate_update_after_submit = True
				doc.save(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Process Model", MAP_NAME) and (new := map_xml(frappe.db.get_value("BPMN Process Model", MAP_NAME, "bpmn_xml"))):
		frappe.db.set_value("BPMN Process Model", MAP_NAME, "bpmn_xml", new)
