# Copyright (c) 2026, one-fm and contributors
"""ProsAlly puts what a changed map cannot route on at the top of its reply, and saves no masked assignee."""

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt

FUNCTIONS = "prosally_routing_check.py"
TOOL = "ProsAlly \u2013 Tool Modify Process v2"

# Wraps the tool's own update_turn, since a turn refuses a second output once it is answered.
CHECK = """def _routed_write(conversation, write=update_turn, before=current_xml, load=import_script, outcome=result, **kwargs):
    done = kwargs.get("output") or {}
    if done.get("bpmn_xml"):
        done["bpmn_xml"], problems = load("ProsAlly: Lib Map XML").routing_check(before, done["bpmn_xml"])
        if problems:
            outcome["open_problems"] = problems
            done["response"] = load("ProsAlly: Lib Replies").with_open_problems(done["response"], problems)
    return write(conversation, **kwargs)


update_turn = _routed_write

"""
TOOL_EDITS = (
	("if _phased:\n    _libs = ", CHECK + "if _phased:\n    _libs = "),
	(
		'result["issues"] = len(problems)\n',
		'result["issues"] = len(problems) + len(result.get("open_problems") or [])\n',
	),
)

REPLY = '''def with_open_problems(response: str, problems: list) -> str:
	"""The reply led by the open problems, without the claim that all was kept or a second list of them."""
	import re

	response = response.replace(" All existing configurations have been preserved.", "")
	response = re.sub(r"\\n\\n" + re.escape(frappe._("These decisions need your attention:")) + r"(?:\\n- .*)+", "", response)
	head = frappe._("The change is made, but these problems are still open:")
	return head + "\\n- " + "\\n- ".join(problems) + "\\n\\n" + response


'''

WRITER_RULES = (
	"\nHow removing works:",
	"- A new decision tests only action from a user task before it, a value an earlier script sets, or a document field. "
	"Otherwise add the step that sets it, or make one path the default.\n"
	"- A path that loops back goes to the step that makes the decision again, never straight to the decision.\n"
	"- Never write a hidden value such as [EMAIL_1] into a step. Assign a role instead.\n"
	"- When a case must be kept away from a role, give that path its own copy of every later step, assigned to another role and named for the case, such as Investigate (conflict of interest). Or list it in skipped.\n"
	"\nHow removing works:",
)


def execute():
	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not agent:
		return
	functions = (DATA / FUNCTIONS).read_text().lstrip()
	anchor = "def _condition_text("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Map XML",
		"script",
		((anchor, functions + anchor),),
		"def routing_check(",
	)
	anchor = "def join_confirmation("
	apply_edits(
		"Server Script",
		"ProsAlly: Lib Replies",
		"script",
		((anchor, REPLY + anchor),),
		"def with_open_problems(",
	)
	apply_edits("Server Script", TOOL, "script", TOOL_EDITS, "_routed_write")
	edit_prompt(agent, "operation_writer", (WRITER_RULES,), "never straight to the decision")
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
