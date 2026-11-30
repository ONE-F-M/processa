# Copyright (c) 2026, one-fm and contributors
"""ProsAlly's Finalize runs the redirect or clarify tool that Classify Intent routed to, when the model skipped it.

Redirect and Clarify call the library helpers Finalize calls, and Classify Intent records the routed tool on the
turn. A script already carrying the change is skipped, one whose anchors moved is logged and left as it is.
"""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import task_scripts
from processa.patches.v1_0.prosally_replies_move_to_library import MODEL_NAME, execute as approve_tasks
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.patches.v1_0.prosally_stage_replies_move_to_library import LIBRARY, LOAD

REASON = "ProsAlly Finalize, Redirect and Clarify run the same stage reply helpers."
TURN_IMPORT = "from processa.processa_engine.agent_runtime.turn_state import get_turn, update_turn\n"
ROUTE_LINE = 'update_turn(context_docname, routed_tool=result.get("next"))\n'
REDIRECT_TAIL = f'{LOAD}\nresult["response"] = _stage_lib.redirect_output(context_docname, instance)["response"]\n'
CLARIFY_TAIL = (
	f"{LOAD}\n"
	"_reply = _stage_lib.clarify_output(context_docname)\n"
	'result["response"] = _reply["response"]\n'
	'result["options"] = _reply["options"]\n'
)
FALLBACK = 'else:\n    output = {\n        "intent": "CLARIFY",\n'
RUN_ROUTED_TOOL = (
	'elif turn.get("routed_tool") == "clarify":\n'
	"    _stage_lib.clarify_output(context_docname)\n"
	'    result["finalized"] = True\n'
	'    result["ran"] = "clarify"\n'
	'elif turn.get("routed_tool") == "redirect":\n'
	"    _stage_lib.redirect_output(context_docname, instance)\n"
	'    result["finalized"] = True\n'
	'    result["ran"] = "redirect"\n'
)


def record_route(script: str) -> str:
	return script.rstrip("\n") + "\n\n" + ROUTE_LINE


def replace_body(tail: str):
	def edit(script: str) -> str | None:
		return script[: script.index(TURN_IMPORT)] + tail if script.count(TURN_IMPORT) == 1 else None

	return edit


def finalize_runs_routed_tool(script: str) -> str | None:
	return with_edits(script, ((TURN_IMPORT, TURN_IMPORT + LOAD + "\n"), (FALLBACK, RUN_ROUTED_TOOL + FALLBACK)))


# task id -> (text a changed script carries, the edit)
EDITS = {
	"classify_intent": ("routed_tool", record_route),
	"redirect": (LOAD, replace_body(REDIRECT_TAIL)),
	"clarify": (LOAD, replace_body(CLARIFY_TAIL)),
	"finalize": ("routed_tool", finalize_runs_routed_tool),
}


def execute():
	model = frappe.db.get_value("BPMN Process Model", MODEL_NAME, ["bpmn_xml", "process_name"], as_dict=True)
	if not model or not frappe.db.exists("Server Script", LIBRARY):
		return
	scripts = task_scripts(model.bpmn_xml or "")
	for task_id, (marker, edit) in EDITS.items():
		name = scripts.get(task_id)
		script = frappe.db.get_value("Server Script", name, "script") if name else None
		if script is None:
			continue
		edited = script if marker in script else edit(script)
		if edited is None:
			frappe.log_error(
				title="prosally_finalize_runs_the_routed_tool: anchors not found",
				message=f"Server Script {name} does not carry each anchor exactly once; it is left as it is.",
			)
			continue
		if edited != script:
			frappe.db.set_value("Server Script", name, "script", edited)
	approve_tasks(LIBRARY, "prosally_lib_stage_replies.py", (), LOAD, tuple(EDITS), REASON)
