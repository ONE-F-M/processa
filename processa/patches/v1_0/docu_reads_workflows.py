"""Docu answers "does this DocType have a workflow?" from the site, without redesigning the form.

The classifier gains READ_WORKFLOW and routes it to a new read_workflow stage. The stage is a read-only
Server Script that lists the workflows on the open DocType (or the one the message names), and the reply
is written from what it read. Idempotent: every edit checks for its own result first, a site without the
Docu agent, its classify script or its map is left alone, and the map is recompiled when the stage is added.
"""

import frappe

from processa.patches.v1_0.chat_agents_post_failed_turn_error import apply_edit

AGENT_ID = "docu_agent"
MAP = "Docu \u2013 DocType Agent"
READ_SCRIPT = "Docu \u2013 Tool Read Workflow"
CLASSIFY_API = "docu_tool_classify_intent"
STAGE = "read_workflow"
EDIT_SCRIPT = "Docu \u2013 Tool Edit Field Property"
# The edit script's add-field reply used to say only "after <field>" or "at the end"; it now carries the section
# and both neighbours that apply_doctype computes and returns in its notes.
EDIT_WORDS = (
	'_lines.append(frappe._("Added {0} ({1}) {2}").format(_label, _kind_text, _where))',
	'_lines.append(frappe._("Added {0} ({1})").format(_label, _kind_text))',
)
EDIT_NOTES = (
	"                _res = apply_doctype(json.dumps(_ir), confirm=1)\n",
	"                _res = apply_doctype(json.dumps(_ir), confirm=1)\n"
	'                _lines = _lines + list(_res.get("notes") or [])\n',
)

INTENT_ANCHOR = "\n- DISAMBIGUATE "
INTENT_RULE = (
	"\n- READ_WORKFLOW: the user asks whether a DocType has a workflow, or what its workflow is: its states, "
	'its transitions or who may approve ("does Leave Request have a workflow?", "what is the approval '
	'flow of this form?"). It only reads; it never designs or changes a form, so never answer it with '
	"CREATE, MODIFY or DISAMBIGUATE. The open form, or the DocType the message names, is enough."
)
ENUM_OLD = "|DISAMBIGUATE|"
ENUM_NEW = "|READ_WORKFLOW|DISAMBIGUATE|"

SYSTEM_OLD = "(3) If next is clarify: call clarify, then finalize, then stop."
SYSTEM_MARKER = "If next is read_workflow:"
SYSTEM_NEW = (
	SYSTEM_OLD
	+ " If next is read_workflow: call read_workflow, then finalize, then stop. A question about a "
	"workflow never redesigns the form: do not call write_schema or clarify for it."
)

ACCEPT_OLD = '"DISAMBIGUATE") and intent not in _cheap_intents:'
ACCEPT_NEW = '"READ_WORKFLOW", "DISAMBIGUATE") and intent not in _cheap_intents:'
ROUTE_OLD = '}.get(intent, "write_schema")'
ROUTE_NEW = ', "READ_WORKFLOW": "read_workflow"}.get(intent, "write_schema")'

READ_SCRIPT_BODY = r"""# Docu - Tool Read Workflow (self-contained, FLAT top-level code; no def/lambda under the shape-tool exec).
# Read-only: lists the workflows on a DocType and replies from what it read. It never creates or edits a workflow.
from processa.processa_engine.agent_runtime.turn_state import get_turn, update_turn
from processa.api.docu_workflows import doctype_for_workflow_question, read_doctype_workflows, workflow_reply

turn = get_turn(context_docname)
doctype = doctype_for_workflow_question(turn.get("doctype", ""), turn.get("user_text", ""))
try:
    reply = workflow_reply(read_doctype_workflows(doctype))
except (frappe.ValidationError, frappe.PermissionError) as e:
    reply = str(e)

update_turn(
    context_docname,
    intent="READ_WORKFLOW",
    output={
        "intent": "READ_WORKFLOW",
        "response": reply,
        "doctype_ir": None,
        "diff": None,
        "options": None,
        "suggested_name": None,
    },
    done=True,
)
result["response"] = reply
"""

SHAPE = (
	f'<bpmn:scriptTask id="{STAGE}" name="{STAGE}" spiffworkflow:serverScript="{READ_SCRIPT}"'
	f' spiffworkflow:scriptType="Server Script" spiffworkflow:scriptName="{READ_SCRIPT}">\n'
	"        <bpmn:documentation>Read the workflows on the open DocType (or the one the message names) and reply "
	"with their states and transitions. Read-only. Call only when classify_intent returns next read_workflow."
	"</bpmn:documentation>\n"
	f"        <bpmn:script>{READ_SCRIPT}</bpmn:script>\n"
	"      </bpmn:scriptTask>\n"
	"    "
)
SHAPE_DI = (
	f'<bpmndi:BPMNShape id="{STAGE}_di" bpmnElement="{STAGE}">\n'
	'        <dc:Bounds x="1040" y="660" width="100" height="70" />\n'
	"      </bpmndi:BPMNShape>\n"
	"    "
)


def execute():
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not name or not frappe.db.get_value("Server Script", {"api_method": CLASSIFY_API}, "name"):
		return
	_set_config(name)
	_route_from_classifier()
	if frappe.db.exists("Server Script", READ_SCRIPT):
		frappe.db.set_value("Server Script", READ_SCRIPT, "script", READ_SCRIPT_BODY)
	else:
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": READ_SCRIPT,
				"script_type": "API",
				"script": READ_SCRIPT_BODY,
			}
		).insert(ignore_permissions=True)  # migrate runs as Administrator; no user session
	_add_shape()
	_report_placement_in_edit_reply()


def _set_config(name):
	doc = frappe.get_doc("AI Agent Configuration", name)
	if SYSTEM_MARKER not in (doc.system_prompt or ""):
		doc.system_prompt = (doc.system_prompt or "").replace(SYSTEM_OLD, SYSTEM_NEW, 1)
	for row in doc.sub_prompts:
		if row.sub_agent_id == "intent_classifier" and "READ_WORKFLOW" not in (row.prompt_text or ""):
			row.prompt_text = _teach_classifier(row.prompt_text or "")
	doc.save(ignore_permissions=True)  # migrate runs as Administrator; no user session
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def _teach_classifier(text):
	for anchor, replacement in ((INTENT_ANCHOR, INTENT_RULE + INTENT_ANCHOR), (ENUM_OLD, ENUM_NEW)):
		edited = apply_edit(text, anchor, replacement)
		if edited is None:
			frappe.log_error(
				title="docu_reads_workflows: anchor not found",
				message=f"intent_classifier has no single '{anchor}'; the prompt is left as-is.",
			)
			return text
		text = edited
	return text


def _route_from_classifier():
	for anchor, replacement in ((ACCEPT_OLD, ACCEPT_NEW), (ROUTE_OLD, ROUTE_NEW)):
		_edit_classifier(anchor, replacement)


def _add_shape():
	"""Put read_workflow in the docu_tools box of the map, then recompile the map."""
	from processa.api.deploy import compile_process_model

	xml = frappe.db.get_value("BPMN Process Model", MAP, "bpmn_xml") or ""
	if not xml or f'id="{STAGE}"' in xml:
		return
	if xml.count("</bpmn:adHocSubProcess>") != 1 or xml.count("</bpmndi:BPMNPlane>") != 1:
		frappe.log_error(
			title="docu_reads_workflows: map shape not added",
			message=f"{MAP} does not have exactly one ad-hoc sub-process and one diagram plane.",
		)
		return
	xml = xml.replace("</bpmn:adHocSubProcess>", SHAPE + "</bpmn:adHocSubProcess>")
	frappe.db.set_value(
		"BPMN Process Model",
		MAP,
		"bpmn_xml",
		xml.replace("</bpmndi:BPMNPlane>", SHAPE_DI + "</bpmndi:BPMNPlane>"),
	)
	compile_process_model(MAP)


def _edit_classifier(anchor, replacement):
	name = frappe.db.get_value("Server Script", {"api_method": CLASSIFY_API}, "name")
	doc = frappe.get_doc("Server Script", name)
	edited = apply_edit(doc.script or "", anchor, replacement)
	if edited is None:
		frappe.log_error(
			title="docu_reads_workflows: anchor not found",
			message=f"{name} has no single '{anchor}' line; the script is left as-is.",
		)
	elif edited != doc.script:
		doc.script = edited
		doc.save(ignore_permissions=True)  # migrate runs as Administrator; no user session


def _report_placement_in_edit_reply():
	"""Let the add-field reply of the edit script say where the field landed. A site whose script has no add-field step is left alone."""
	if not frappe.db.exists("Server Script", EDIT_SCRIPT):
		return
	doc = frappe.get_doc("Server Script", EDIT_SCRIPT)
	if '"add_field"' not in (doc.script or ""):
		return
	script = doc.script
	for old, new in (EDIT_WORDS, EDIT_NOTES):
		edited = apply_edit(script, old, new)
		if edited is None:
			frappe.log_error(
				title="docu_reads_workflows: edit script anchor not found",
				message=f"{EDIT_SCRIPT} has no single '{old.strip()}' line; its add-field reply is left as-is.",
			)
			return
		script = edited
	if script != doc.script:
		doc.script = script
		doc.save(ignore_permissions=True)  # migrate runs as Administrator; no user session
