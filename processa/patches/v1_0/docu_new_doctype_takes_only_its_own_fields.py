"""A Docu request for a DocType under a new name takes nothing from the DocType that is open."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits, with_edits

MAP_PATTERN = "Docu%DocType Agent%"
SCRIPT_PATTERN = "Docu%Tool Review Schema"

# Raw bpmn_xml text of the writer's prompt.
PROMPT_OLD = "NOT creating a new one."
PROMPT_NEW = (
	"NOT creating a new one, unless the request asks for a new DocType under another name: then design only the "
	"fields it lists and the layout breaks they need, and copy no field, naming rule or permission from the "
	"definition below."
)

REVIEW_OLD = '    _target_dt = (turn.get("doctype") or "").strip()\n'
REVIEW_NEW = REVIEW_OLD + """    _new_name = (candidate.get("doctype_name") or candidate.get("name") or "").strip()
    # A result under another name is a new DocType, so nothing of the open one carries over.
    if _target_dt and _new_name and _new_name.lower() != _target_dt.lower():
        _baseline, _target_dt, _existing_fieldnames = None, "", set()
        update_turn(context_docname, intent="CREATE")
"""


def execute():
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		apply_edits("Server Script", name, "script", ((REVIEW_OLD, REVIEW_NEW),), "a new DocType, so nothing")
	for name in frappe.get_all(
		"BPMN Process Model", filters={"name": ["like", MAP_PATTERN], "is_active": 1}, pluck="name"
	):
		_edit_prompt(name)


def _edit_prompt(model: str) -> None:
	xml = frappe.db.get_value("BPMN Process Model", model, "bpmn_xml") or ""
	if PROMPT_NEW in xml:
		return
	edited = with_edits(xml, ((PROMPT_OLD, PROMPT_NEW),))
	if edited is None:
		frappe.log_error(
			title="docu_new_doctype_takes_only_its_own_fields: map anchor not found",
			message=f"{model} does not carry the anchor exactly once; its diagram is left as it is.",
		)
		return
	frappe.db.set_value("BPMN Process Model", model, "bpmn_xml", edited)

	from processa.api.deploy import compile_process_model

	compile_process_model(model)
