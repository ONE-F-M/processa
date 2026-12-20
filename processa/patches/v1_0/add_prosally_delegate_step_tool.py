"""ProsAlly gets a delegate_step tool that hands one step of the open map to Logix or Docu.

The tool script and its shape in the tools sub-process are added, the map is recompiled and the prompt
gains a short section on when to call it. Running it again changes nothing once it is in place.
"""

import re

import frappe

AGENT_ID = "prosally_agent"
SCRIPT_NAME = "ProsAlly - Tool Delegate Step"
ADHOC_ID = "prosally_tools"
SHAPE_ID = "delegate_step"
SHAPE_BOUNDS = (1310, 360)
PROMPT_MARKER = "DELEGATING A STEP:"

DOCUMENTATION = (
	"Hands one step of the open map to Logix (a script task) or Docu Agent (the form of a user task) "
	"as background work. Call it only after the designer asked for that step to be written and the map "
	"is saved. It returns at once: the agent's work and its proposal appear in this chat, so tell the "
	"designer it is running and do not wait for it."
)

PARAMS = {
	"properties": {
		"agent": {
			"description": "logix writes the script of a script task; Docu Agent writes the form of a user task.",
			"enum": ["logix", "Docu Agent"],
			"type": "string",
		},
		"step_id": {
			"description": "The id of the script task or user task on the saved map, as read_process_map lists it.",
			"type": "string",
		},
		"brief": {
			"description": "Everything the agent needs to do the step, in the designer's own terms.",
			"type": "string",
		},
	},
	"required": ["agent", "step_id", "brief"],
}

SCRIPT = '''# ProsAlly tool: delegate_step. Hands one step of the open map to Logix or Docu.
from processa.a2a.guardrails import DelegationRefused
from processa.a2a.step_jobs import delegate_step
from processa.ai_agent_registry.definitions.prosally.helpers_step_context import build_step_context
from processa.processa_engine.agent_runtime.turn_state import get_turn

_agent = (task_data.get("agent") or "").strip()
_step_id = (task_data.get("step_id") or "").strip()
_brief = (task_data.get("brief") or "").strip()
_map = get_turn(context_docname).get("diagram_name") or ""

if not (_agent and _step_id and _brief and _map):
    result["output"] = "Nothing was handed over: it needs an agent, a step id, a brief and a saved map."
else:
    _prosally = import_script("ProsAlly: Lib Context").prosally_config()
    _from = frappe.db.get_value("AI Agent Configuration", {"agent_id": _prosally["agent_id"]}, "name")
    try:
        delegate_step(context_docname, _agent, build_step_context(_map, _step_id), _brief, None, _from)
        result["output"] = (
            "Handed step " + _step_id + " to " + _agent + ". Its work shows in this chat as it goes, "
            "with any proposal as a card. Tell the designer it is running and do not wait for it."
        )
    except (frappe.ValidationError, DelegationRefused) as e:
        result["output"] = "Nothing was handed over: " + str(e)
'''

PROMPT_SECTION = """

DELEGATING A STEP:
  - delegate_step hands one script task to logix, or the form of one user task to Docu Agent. Call it only when the designer asked for that step to be written and the map is saved.
  - Name the step by its id from read_process_map and put everything the agent needs in the brief.
  - It returns at once. Tell the designer the work is running in this chat and that a card will offer the result. Do not wait for it, and do not call it twice for the same step.
"""


def _escape_attr(value: str) -> str:
	return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&#34;")


def _shape_element() -> str:
	params = _escape_attr(frappe.as_json(PARAMS, indent=None))
	return (
		f'<bpmn:scriptTask id="{SHAPE_ID}" name="{SHAPE_ID}" spiffworkflow:serverScript="{SCRIPT_NAME}" '
		f'spiffworkflow:scriptType="Server Script" spiffworkflow:scriptName="{SCRIPT_NAME}" '
		f'spiffworkflow:aiToolParams="{params}">\n'
		f"        <bpmn:documentation>{_escape_attr(DOCUMENTATION)}</bpmn:documentation>\n"
		f"        <bpmn:script>{SCRIPT_NAME}</bpmn:script>\n"
		"      </bpmn:scriptTask>"
	)


def _shape_di() -> str:
	x, y = SHAPE_BOUNDS
	return (
		f'<bpmndi:BPMNShape id="{SHAPE_ID}_di" bpmnElement="{SHAPE_ID}">\n'
		f'        <dc:Bounds x="{x}" y="{y}" width="100" height="80" />\n'
		"      </bpmndi:BPMNShape>"
	)


def with_shape(xml: str) -> str:
	"""The map with the delegate_step shape in its tools sub-process; unchanged when it is already there."""
	element = _shape_element()
	existing = re.search(rf'<bpmn:scriptTask id="{SHAPE_ID}".*?</bpmn:scriptTask>', xml, re.S)
	if existing:
		xml = xml[: existing.start()] + element + xml[existing.end() :]
	else:
		adhoc = re.search(rf'<bpmn:adHocSubProcess id="{ADHOC_ID}".*?</bpmn:adHocSubProcess>', xml, re.S)
		close = adhoc.group(0).rfind("<bpmn:completionCondition") if adhoc else -1
		if close < 0:
			frappe.throw(f"The map has no {ADHOC_ID} sub-process with a completion condition.")
		body = adhoc.group(0)
		xml = xml[: adhoc.start()] + body[:close] + element + "\n      " + body[close:] + xml[adhoc.end() :]
	if f'bpmnElement="{SHAPE_ID}"' not in xml:
		plane_end = xml.rfind("</bpmndi:BPMNPlane>")
		xml = xml[:plane_end] + "  " + _shape_di() + "\n    " + xml[plane_end:]
	return xml


def _ensure_script() -> None:
	if not frappe.db.exists("Server Script", SCRIPT_NAME):
		frappe.get_doc(
			{"doctype": "Server Script", "name": SCRIPT_NAME, "script_type": "API", "script": SCRIPT}
		).insert(ignore_permissions=True)  # patch: no user session
	elif frappe.db.get_value("Server Script", SCRIPT_NAME, "script") != SCRIPT:
		frappe.db.set_value("Server Script", SCRIPT_NAME, "script", SCRIPT)


def _update_map(agent: str) -> None:
	from processa.api.deploy import compile_process_model

	model = frappe.db.get_value("AI Agent Configuration", agent, "process_model")
	xml = frappe.db.get_value("BPMN Process Model", model, "bpmn_xml") or ""
	updated = with_shape(xml)
	if updated != xml:
		frappe.db.set_value("BPMN Process Model", model, "bpmn_xml", updated)
		compile_process_model(model)


def _steer_prompt(agent: str) -> None:
	prompt = frappe.db.get_value("AI Agent Configuration", agent, "system_prompt") or ""
	if PROMPT_MARKER not in prompt:
		frappe.db.set_value(
			"AI Agent Configuration", agent, "system_prompt", prompt.rstrip() + PROMPT_SECTION, update_modified=False
		)
		frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	_ensure_script()
	_update_map(agent)
	_steer_prompt(agent)
