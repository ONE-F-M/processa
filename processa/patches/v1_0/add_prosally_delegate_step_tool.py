"""ProsAlly gets the delegate_step tool script and a prompt section on when to call it.

The tool shape itself is drawn on the map's canvas on each site. Running this again changes nothing.
"""

import frappe

AGENT_ID = "prosally_agent"
SCRIPT_NAME = "ProsAlly - Tool Delegate Step"
PROMPT_MARKER = "DELEGATING A STEP:"

SCRIPT = '''# ProsAlly tool: delegate_step. Hands one step of the open map to Logix or Docu.
from processa.a2a.step_jobs import delegate_step
from processa.processa_engine.agent_runtime.turn_state import get_turn

_steps = import_script("ProsAlly: Lib Step Context")
_agent = (task_data.get("agent") or "").strip()
_step_id = (task_data.get("step_id") or "").strip()
_brief = (task_data.get("brief") or "").strip()
_map = get_turn(context_docname).get("diagram_name") or ""

if not (_agent and _step_id and _brief and _map):
    result["output"] = "Nothing was handed over: it needs an agent, a step id, a brief and a saved map."
else:
    _from = frappe.db.get_value("AI Agent Configuration", {"agent_id": "prosally_agent"}, "name")
    try:
        delegate_step(context_docname, _agent, _steps.build_step_context(_map, _step_id), _brief, None, _from)
        result["output"] = (
            "Handed step " + _step_id + " to " + _agent + ". Its work shows in this chat as it goes, "
            "with any proposal as a card. Tell the designer it is running and do not wait for it."
        )
    except frappe.ValidationError as e:
        result["output"] = "Nothing was handed over: " + str(e)
'''

PROMPT_SECTION = """

DELEGATING A STEP:
  - delegate_step hands one script task to logix, or the form of one user task to Docu Agent. Call it only when the designer asked for that step to be written and the map is saved.
  - Name the step by its id from read_process_map and put everything the agent needs in the brief.
  - It returns at once. Tell the designer the work is running in this chat and that a card will offer the result. Do not wait for it, and do not call it twice for the same step.
"""


def _ensure_script() -> None:
	if not frappe.db.exists("Server Script", SCRIPT_NAME):
		frappe.get_doc(
			{"doctype": "Server Script", "name": SCRIPT_NAME, "script_type": "API", "script": SCRIPT}
		).insert(ignore_permissions=True)  # patch: no user session
	elif frappe.db.get_value("Server Script", SCRIPT_NAME, "script") != SCRIPT:
		frappe.db.set_value("Server Script", SCRIPT_NAME, "script", SCRIPT)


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
	_steer_prompt(agent)
