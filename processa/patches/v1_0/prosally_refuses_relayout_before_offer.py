# Copyright (c) 2026, one-fm and contributors
"""ProsAlly refuses a layout request at once when the diagram holds an element the layout cannot place.

Lib Layout and Lib Stage Replies take the new code, and Classify Intent answers before it offers the layout.
A script already carrying the change is skipped, one whose anchor moved is logged and left as it is.
"""

import frappe

from processa.patches.v1_0 import prosally_stage_replies_scoped_confirmation
from processa.patches.v1_0.logix_helpers_move_to_libraries import task_scripts
from processa.patches.v1_0.prosally_layout_move_to_library import LIBRARY, LOAD
from processa.patches.v1_0.prosally_replies_move_to_library import MODEL_NAME
from processa.patches.v1_0.prosally_replies_move_to_library import execute as approve_tasks
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits

REASON = "ProsAlly Classify Intent refuses a layout request before offering it when the layout cannot place an element."
MARKER = "_layout_lib.can_relayout(current_xml)"
ANCHOR = "    else:\n        # An action intent not confirmed yet;"
REFUSAL = (
	'    elif intent == "RELAYOUT" and not _layout_lib.can_relayout(current_xml):\n'
	"        update_turn(context_docname, output=_layout_lib.relayout_output(current_xml, message), done=True)\n"
	'        result["next"] = "finalize"\n'
)


def execute():
	prosally_stage_replies_scoped_confirmation.execute()
	model_xml = frappe.db.get_value("BPMN Process Model", MODEL_NAME, "bpmn_xml")
	name = task_scripts(model_xml).get("classify_intent") if model_xml else None
	script = frappe.db.get_value("Server Script", name, "script") if name else None
	if script is None:
		return
	if MARKER not in script:
		edited = with_edits(script, ((ANCHOR, REFUSAL + ANCHOR),))
		if edited is None:
			frappe.log_error(
				title="prosally_refuses_relayout_before_offer: anchor not found",
				message=f"Server Script {name} does not carry the anchor exactly once; it is left as it is.",
			)
			return
		frappe.db.set_value("Server Script", name, "script", edited)
	approve_tasks(LIBRARY, "prosally_lib_layout.py", (), LOAD, ("classify_intent",), REASON)
