"""ProsAlly gives a status step with no editable role the role of its lane, without asking the model."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

MAP_XML = "ProsAlly: Lib Map XML"
REPLIES = "ProsAlly: Lib Replies"
MODIFY = "ProsAlly – Tool Modify Process v2"

LINT_FINDINGS = "def lint_findings("
SET_ROLES = r'''def set_lane_roles(xml: str, ids: list) -> tuple:
	"""Give each step in ids its lane's role; returns the XML, the (step, role) set and the steps left."""
	import re
	from xml.etree import ElementTree as ET

	register_namespaces()
	root = ET.fromstring(xml)
	elements = {e.get("id"): e for e in root.iter() if e.get("id")}
	bpmn = "{" + _ns()["bpmn"] + "}"
	lanes = {
		(ref.text or "").strip(): lane.get("name")
		for lane in root.iter(bpmn + "lane")
		for ref in lane.findall(bpmn + "flowNodeRef")
	}
	done, left = [], []
	for element_id in ids:
		element = elements.get(element_id)
		if element is None or (element.get("{" + _ns()["spiffworkflow"] + "}onlyAllowEdit") or "").strip():
			continue
		name = " ".join((element.get("name") or element_id).split())
		role = lanes.get(element_id)
		if not role or not frappe.db.exists("Role", role):
			left.append(name)
			continue
		tag = re.search(r'<[\w:]+\s[^<>]*?\bid="' + re.escape(element_id) + r'"[^<>]*?(?=\s*/?>)', xml)
		opening = re.sub(r'\s+spiffworkflow:onlyAllowEdit="\s*"', "", tag.group(0))
		value = role.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
		xml = xml[: tag.start()] + opening + ' spiffworkflow:onlyAllowEdit="' + value + '"' + xml[tag.end() :]
		done.append((name, role))
	return xml, done, left


'''

LINT_PROMPT = "def lint_prompt("
ROLE_REPLIES = r'''def edit_role_note(done: list, left: list) -> str:
	"""The reply lines for the editable roles taken from the lanes."""
	parts = []
	if done:
		lines = ["- {}: {}".format(quoted(step), role) for step, role in done]
		parts.append("\n".join([frappe._("Set who can edit:"), *lines]))
	if left:
		names = ", ".join(quoted(step) for step in left)
		parts.append(frappe._("No role set for {0}, because the lane is not a role. Choose one in the editor.").format(names))
	return "".join("\n\n" + part for part in parts)


def without_role_items(items: list) -> list:
	import re

	return [item for item in items if not re.search(r"edit(?:able|ing)? role|allow edit", str(item), re.I)]


'''

START = "lint_fix = None\nif _ctx_lib.lint_fix_requested("
START_WITH_ROLES = "_role_ids = []\n_roles_only = False\n" + START
SCOPE = '        scope = lint_fix["scope"]\n        convert = None\n'
SCOPE_AND_ROLES = SCOPE + r'''        _role_ids = [_f["id"] for _f in lint_fix["fix"] if _f["rule"] == "workflow-state-missing-edit-role"]
        lint_fix["fix"] = [_f for _f in lint_fix["fix"] if _f["id"] not in _role_ids]
        _roles_only = bool(_role_ids) and not lint_fix["fix"]
'''
BESIDE = '    _beside = _ctx_lib.findings_beside_edits(_mixed, _found, scope["id"] if scope else "")\n'
BESIDE_WITHOUT_ROLES = BESIDE + r'''    _role_ids = [_f["id"] for _f in _beside if _f["rule"] == "workflow-state-missing-edit-role"]
    _beside = [_f for _f in _beside if _f["id"] not in _role_ids]
'''
OPERATIONS = "if not _phased and current_xml.strip() and not (scope"
OPERATIONS_UNLESS_ROLES = "if not _phased and not _roles_only and current_xml.strip() and not (scope"
LOOP = "range(0 if _ops_failed or _phased or _label_xml is not None else"
LOOP_UNLESS_ROLES = "range(0 if _ops_failed or _phased or _roles_only or _label_xml is not None else"
UNMET = "                _not_done = _replies.unmet_items(_check, ir_dict)\n"
UNMET_WITHOUT_ROLES = UNMET + r'''                if _role_ids:
                    _not_done = _replies.without_role_items(_not_done)
'''
LABELS = "if _label_xml is not None:\n    output = {"
ROLES_ONLY = r'''if _roles_only:
    _with_roles, _roles_done, _roles_left = _xml_lib.set_lane_roles(current_xml, _role_ids)
    output = {
        "intent": "BPMN_MODIFIED" if _roles_done else "CLARIFY",
        "action_intent": "MODIFY_EXISTING",
        "response": (_replies.edit_role_note(_roles_done, _roles_left) + _replies.lint_leftovers(lint_fix)).strip(),
        "scope_id": scope["id"] if scope else "",
        "options": [],
    }
    if _roles_done:
        output["bpmn_xml"] = _xml_lib.put_back_libraries(_with_roles, _libraries)
    update_turn(context_docname, output=output, done=True)
    result["modified"] = bool(_roles_done)

'''
FINAL = "if not (_truncated_error or _ops_failed or _phased or _label_xml is not None):"
FINAL_UNLESS_ROLES = "if not (_truncated_error or _ops_failed or _phased or _roles_only or _label_xml is not None):"
RESTORE = "    if current_xml.strip() and merged_xml.strip():\n        merged_xml = _xml_lib.restore_call_activities"
ROLES_THEN_RESTORE = r'''    _roles_done, _roles_left = [], []
    if _role_ids and merged_xml.strip():
        merged_xml, _roles_done, _roles_left = _xml_lib.set_lane_roles(merged_xml, _role_ids)
''' + RESTORE
NOTE = "        _reply = _reply + _replies.not_done_note(_skipped + _not_done)\n"
ROLE_NOTE = r'''        if _role_ids:
            _skipped = _replies.without_role_items(_skipped)
            _reply = _reply + _replies.edit_role_note(_roles_done, _roles_left)
            _changed = _changed or bool(_roles_done)
''' + NOTE

MAP_XML_EDITS = ((LINT_FINDINGS, SET_ROLES + LINT_FINDINGS),)
REPLIES_EDITS = ((LINT_PROMPT, ROLE_REPLIES + LINT_PROMPT),)
MODIFY_EDITS = (
	(START, START_WITH_ROLES),
	(SCOPE, SCOPE_AND_ROLES),
	(BESIDE, BESIDE_WITHOUT_ROLES),
	(OPERATIONS, OPERATIONS_UNLESS_ROLES),
	(LOOP, LOOP_UNLESS_ROLES),
	(UNMET, UNMET_WITHOUT_ROLES),
	(LABELS, ROLES_ONLY + LABELS),
	(FINAL, FINAL_UNLESS_ROLES),
	(RESTORE, ROLES_THEN_RESTORE),
	(NOTE, ROLE_NOTE),
)


def execute():
	# The tool step calls both library functions, so it changes only when the libraries have them.
	for name, edits, marker in (
		(MAP_XML, MAP_XML_EDITS, "def set_lane_roles("),
		(REPLIES, REPLIES_EDITS, "def edit_role_note("),
	):
		if not frappe.db.exists("Server Script", name):
			return
		apply_edits("Server Script", name, "script", edits, marker)
		if marker not in frappe.db.get_value("Server Script", name, "script"):
			return
	if frappe.db.exists("Server Script", MODIFY):
		apply_edits("Server Script", MODIFY, "script", MODIFY_EDITS, "set_lane_roles(")
