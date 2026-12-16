"""The Testing Agent takes its criteria from the coding agent's instruction, so both reports number them the same.

Two stored Server Scripts change, each by exact-anchor replace:

- Testing Agent: Read Instruction: the newest coding delegation on the Work Item that carries numbered criteria supplies
  them, in the "AC n" form criteria_for reads. The criteria_count gateway then skips the Criteria Reader model. A
  delegation whose payload cannot be read is noted and the criteria come from the Work Item as before;
- Testing Agent: Prepare PR Comment: the comment says which of those happened.

A script is left alone when it already has the change or does not have the lines the change goes on."""

import frappe

from processa.patches.v1_0.testing_agent_criteria_are_the_work_items_own import (
	COMMENT,
	COMMENT_ADD,
	READ_INSTRUCTION,
)

READ_OLD = '''_own = _own_criteria(frappe.db.get_value("Work Item", work_item, "description") if work_item else "")
_asked = len(criteria)
criteria_source = "instruction"
if _own:
    criteria = _own
    criteria_source = "work_item"
elif work_item:
    criteria_source = "derived"
result["criteria_source"] = criteria_source
result["criteria_check"] = {"work_item_count": len(_own), "orchestrator_count": _asked, "mismatch": bool(_own) and len(_own) != _asked}
'''
READ_NEW = '''# Same pattern as CRITERION in processa/agents_sandbox/criteria.py, so the ids and wording match the coding agent's evidence table.
_CODER_AC = re.compile(r"^\\s*(?:[-*]\\s*)?\\**(AC\\d+)\\**\\s*[:.)\\-]\\s*(.+?)\\s*$", re.M)


def _coding_agent_criteria(_wi):
    _rows = frappe.get_all(
        "Agent Delegation",
        filters={"reference_doctype": "Work Item", "reference_name": _wi, "worker_agent": ["not like", "Testing Agent%"], "a2a_task": ["is", "set"]},
        fields=["a2a_task"], order_by="creation desc",
    )
    _unreadable = False
    for _row in _rows:
        try:
            _text = (frappe.parse_json(frappe.db.get_value("A2A Task", _row.a2a_task, "request_payload") or "{}") or {}).get("instruction") or ""
        except ValueError:
            _unreadable = True
            continue
        _found = {}
        for _id, _t in _CODER_AC.findall(_text):
            _found.setdefault(_id, _t)
        if _found:
            return [_i + " " + _t for _i, _t in _found.items()], False
    return [], _unreadable


_own = _own_criteria(frappe.db.get_value("Work Item", work_item, "description") if work_item else "")
_asked = len(criteria)
_coder, _unreadable = _coding_agent_criteria(work_item) if work_item else ([], False)
criteria_source = "instruction"
if _coder:
    criteria = _coder
    criteria_source = "coding_agent"
elif _own:
    criteria = _own
    criteria_source = "work_item"
elif work_item:
    criteria_source = "derived"
result["criteria_source"] = criteria_source
result["criteria_note"] = "coding_agent_unreadable" if _unreadable and not _coder else ""
result["criteria_check"] = {"work_item_count": len(_own), "orchestrator_count": _asked, "mismatch": bool(_own) and not _coder and len(_own) != _asked}
'''

COMMENT_MORE = '''if task_data.get("criteria_source") == "coding_agent":
    result["comment_summary"] += " The criteria are numbered as in the coding agent's evidence table."
if task_data.get("criteria_note") == "coding_agent_unreadable":
    result["comment_summary"] += " The coding agent's instruction could not be read, so the Testing Agent numbered the criteria."
'''


def read_instruction(script):
	"""The script taking its criteria from the coding agent, or None when it already does or is not the text this expects."""
	if not script or "_coding_agent_criteria" in script or script.count(READ_OLD) != 1:
		return None
	return script.replace(READ_OLD, READ_NEW)


def pr_comment(script):
	"""The script saying where the numbering came from, or None when it does, or is not the text this expects."""
	if not script or "coding_agent_unreadable" in script or script.count(COMMENT_ADD) != 1:
		return None
	return script.replace(COMMENT_ADD, COMMENT_ADD + COMMENT_MORE)


def execute():
	for name, change in ((READ_INSTRUCTION, read_instruction), (COMMENT, pr_comment)):
		if frappe.db.exists("Server Script", name) and (new := change(frappe.db.get_value("Server Script", name, "script"))):
			frappe.db.set_value("Server Script", name, "script", new)
