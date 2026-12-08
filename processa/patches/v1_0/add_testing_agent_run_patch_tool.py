"""The Testing Agent can run a patch the app lists in patches.txt on the test site and then read what it changed: the Sandbox Tool
script, a prompt step, and the tool on the "Testing Agent v1" map's Tools box. The sandbox refuses any name patches.txt does not list."""

import frappe

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME, add_script_tool
from processa.patches.v1_0.add_testing_agent_sandbox_tools import HEADER, NEEDS_BRIEF

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5g. A criterion about a patch (a backfill, a data fix) is tested by running it: seed the rows the patch changes, call run_patch"
	" with the patch's dotted module name from the app's patches.txt (once per run; a name not listed there is refused), then read"
	" what it changed with get_value or in a spec. If the patch raises, the error comes back as 'raised'."
)
SCRIPT_NAME = "Sandbox Tool: Run Patch"
SCRIPT = (
	"# Sandbox tool: run_patch. Runs one patch the app lists in patches.txt on the test site, once per run.\n"
	"from processa.agents_sandbox.sandbox.ops import sandbox_dispatch\n\n"
	+ HEADER
	+ f"""\
patch = (task_data.get("patch") or "").strip()

if not (target_app and git_branch and work_item_description and run_id):
    result["error"] = {NEEDS_BRIEF}
elif not patch:
    result["error"] = "patch is required."
else:
    _dispatch = sandbox_dispatch(
        "run_patch", target_app, git_branch, work_item_description, {{"run_id": run_id, "patch": patch}}, context_docname,
        bpmn_id=bpmn_id, instance=instance
    )
    if not _dispatch.get("ok"):
        result["error"] = _dispatch.get("error")
    else:
        result.update(_dispatch["response"])
"""
)
MAP_TOOL = {
	"tool_id": "run_patch", "name": "Run a patch", "script": SCRIPT_NAME,
	"description": "Run one patch the app lists in patches.txt on the test site, once per run, then read what it changed with get_value or "
	"a spec. A name that is not listed is refused; a patch that raises answers 'raised'.",
	"properties": {"patch": {"type": "string", "description": "The patch's dotted module path, as listed in the app's patches.txt."}},
	"required": ["patch"],
}


def map_xml(xml):
	"""The map XML with the run_patch tool on its Tools box, or None when it is already there or the map is not the expected one."""
	return add_script_tool(xml, **MAP_TOOL)


def patched(prompt):
	"""The prompt with step 5g added before step 6, or None when it is not the text this expects."""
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
	for name in AGENTS:
		if frappe.db.exists("AI Agent Configuration", name):
			doc = frappe.get_doc("AI Agent Configuration", name)
			if new := patched(doc.system_prompt):
				doc.system_prompt = new
				doc.flags.ignore_validate_update_after_submit = True
				doc.save(ignore_permissions=True)  # patch, no user session
	if frappe.db.exists("BPMN Process Model", MAP_NAME) and (new := map_xml(frappe.db.get_value("BPMN Process Model", MAP_NAME, "bpmn_xml"))):
		frappe.db.set_value("BPMN Process Model", MAP_NAME, "bpmn_xml", new)
