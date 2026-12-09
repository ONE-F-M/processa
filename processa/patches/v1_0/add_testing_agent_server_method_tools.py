"""The Testing Agent can call a whitelisted server method and read field values on the test site: two connector operations, the
Sandbox Tool scripts the agent calls, and the two tools on the "Testing Agent v1" map's Tools box."""

import frappe

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME, add_script_tool

from processa.processa_connectors.seed import import_operation
from processa.patches.v1_0.add_agent_sandbox_run_tests_and_pull_request_operations import CONNECTOR, HANDLER
from processa.patches.v1_0.add_agent_sandbox_fast_operations import OPERATIONS as FAST_OPERATIONS
from processa.patches.v1_0.add_testing_agent_sandbox_tools import HEADER, NEEDS_BRIEF

# The fields every sandbox operation shares (target app, branch, work item), taken from the operation that adds only one of its own.
_SHARED_FIELDS = [f for f in next(o for o in FAST_OPERATIONS if o["value"] == "trigger_job")["fields"] if f["name"] != "method"]


def _field(name, label, kind, help_text, required=True):
	return {"name": name, "label": label, "type": kind, "required": required, "help": help_text}


_RUN_ID = _field("run_id", "Run id", "String", "The run these belong to: the same id prepare_site and checkout_pr_head used.")


def _operation(value, label, description, output, *fields):
	return {
		"value": value, "label": label,
		"description": description + " Answers within the fast wait; needs the Work Item's sandbox Job session.",
		"executionType": "Python Handler", "handlerPath": HANDLER, "output": output, "fields": [*_SHARED_FIELDS, *fields],
	}


AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5c. A criterion about server behaviour (validation, a hook, a whitelisted method) needs no browser: call_method calls a"
	" whitelisted method of the app under test as a role's test user (an error it raises comes back as 'raised'), and get_value reads"
	" fields of the newest rows of a DocType to check what was stored. Use seed_docs first when the check needs a document."
)


def patched(prompt):
	"""The prompt with step 5c added before step 6, or None when it is not the text this expects."""
	if not prompt or STEP in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


OPERATIONS = [
	_operation(
		"call_method", "Call a server method",
		"Call a whitelisted method of the app under test on the test site as a role's test user (Administrator if no role). "
		+ "A method outside the app, or one that is not whitelisted, is refused. An error the method raises comes back as 'raised'.",
		{"result": "What the method returned", "raised": "The error type and message, if the method raised"},
		_RUN_ID,
		_field("method", "Method", "String", "A dotted path of a whitelisted method in the app under test."),
		_field("kwargs", "Arguments", "Text", "A JSON object of keyword arguments.", required=False),
		_field("role", "Role", "String", "One of the roles prepare_site made a test user for.", required=False),
	),
	_operation(
		"get_value", "Read field values",
		"Read fields of the newest rows of a DocType on the test site, to check what a server rule stored. Auth and token "
		+ "DocTypes are refused.",
		{"rows": "The rows, newest first"},
		_RUN_ID,
		_field("doctype", "DocType", "String", "The DocType to read."),
		_field("fields", "Fields", "Text", "A JSON list of field names, at most 30."),
		_field("filters", "Filters", "Text", "A JSON object of field to value, or to [operator, value].", required=False),
		_field("limit", "Rows", "String", "How many rows, at most 50 (default 20).", required=False),
	),
]


def _tool(action, comment, parse, check, send):
	return (
		f"# Sandbox tool: {action}. {comment}\n"
		"from processa.agents_sandbox.sandbox.ops import sandbox_dispatch\n\n"
		+ HEADER
		+ parse
		+ f"""
if not (target_app and git_branch and work_item_description and run_id):
    result["error"] = {NEEDS_BRIEF}
elif {check}:
    result["error"] = "{action} is missing a required argument."
else:
    _dispatch = sandbox_dispatch(
        "{action}", target_app, git_branch, work_item_description, {send}, context_docname,
        bpmn_id=bpmn_id, instance=instance
    )
    if not _dispatch.get("ok"):
        result["error"] = _dispatch.get("error")
    else:
        result.update(_dispatch["response"])
"""
	)


def _json(*names):
	return "".join(f'{n} = task_data.get("{n}")\nif isinstance({n}, str) and {n}.strip():\n    {n} = frappe.parse_json({n})\n' for n in names)


CALL_METHOD = _tool(
	"call_method", "Calls a whitelisted method of the app under test as a role's test user and returns what it returned or raised.",
	_json("kwargs") + 'method = (task_data.get("method") or "").strip()\nrole = (task_data.get("role") or "").strip() or None\n',
	"not method",
	'{"run_id": run_id, "method": method, "kwargs": kwargs or {}, "role": role}',
)
GET_VALUE = _tool(
	"get_value", "Reads fields of the newest rows of a DocType on the test site. Read only.",
	_json("fields", "filters") + 'doctype = (task_data.get("doctype") or "").strip()\nlimit = task_data.get("limit") or 20\n',
	"not doctype or not fields",
	'{"run_id": run_id, "doctype": doctype, "fields": fields, "filters": filters or {}, "limit": int(limit)}',
)
SCRIPTS = {"Sandbox Tool: Call Method": CALL_METHOD, "Sandbox Tool: Get Value": GET_VALUE}


_STR = {"type": "string"}
MAP_TOOLS = (
	{
		"tool_id": "call_method", "name": "Call a server method", "script": "Sandbox Tool: Call Method",
		"description": "Call a whitelisted method of the app under test on the test site as a role's test user. An error it raises comes back as 'raised'.",
		"properties": {
			"method": {**_STR, "description": "A dotted path of a whitelisted method in the app under test."},
			"kwargs": {"type": "object", "description": "Keyword arguments for the method."},
			"role": {**_STR, "description": "One of the roles prepare_site made a test user for (Administrator if left out)."},
		},
		"required": ["method"],
	},
	{
		"tool_id": "get_value", "name": "Read field values", "script": "Sandbox Tool: Get Value",
		"description": "Read fields of the newest rows of a DocType on the test site, to check what a server rule stored. Read only.",
		"properties": {
			"doctype": {**_STR, "description": "The DocType to read."},
			"fields": {"type": "array", "items": _STR, "description": "Field names, at most 30."},
			"filters": {"type": "object", "description": "Field to value, or to [operator, value]."},
			"limit": {"type": "integer", "description": "How many rows, at most 50 (default 20)."},
		},
		"required": ["doctype", "fields"],
	},
)


def map_xml(xml):
	"""The map XML with both tools on its Tools box, or None when nothing was added."""
	changed = None
	for tool in MAP_TOOLS:
		changed = add_script_tool(changed or xml, **tool) or changed
	return changed


def execute():
	for name, script in SCRIPTS.items():
		if frappe.db.exists("Server Script", name):
			frappe.db.set_value("Server Script", name, "script", script)
			continue
		frappe.get_doc({
			"doctype": "Server Script", "name": name, "script_type": "API",
			"allow_guest": 0, "disabled": 0, "script": script,
		}).insert(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Connector", CONNECTOR):
		for idx, operation in enumerate(OPERATIONS, start=13):
			import_operation(CONNECTOR, operation, idx)
	for name in AGENTS:
		if frappe.db.exists("AI Agent Configuration", name):
			doc = frappe.get_doc("AI Agent Configuration", name)
			if new := patched(doc.system_prompt):
				doc.system_prompt = new
				doc.flags.ignore_validate_update_after_submit = True
				doc.save(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Process Model", MAP_NAME) and (new := map_xml(frappe.db.get_value("BPMN Process Model", MAP_NAME, "bpmn_xml"))):
		frappe.db.set_value("BPMN Process Model", MAP_NAME, "bpmn_xml", new)
