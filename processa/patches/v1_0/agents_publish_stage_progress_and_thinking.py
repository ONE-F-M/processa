"""Logix and Docu stage scripts publish a progress line when their model call starts; thinking budgets rise.

A script already carrying the line is skipped, and one without exactly one model call is logged and left as it is.
A site without these scripts or agents is left unchanged.
"""

import frappe

IMPORT = "from processa.processa_engine.agent_runtime import turn_signal"
MARKER = "turn_signal.publish_progress("

# Server Script name pattern -> (text that appears on the model-call line exactly once, progress line).
STAGES = {
	"Logix%Tool Finalize": ("complete(system=_tsys", "Writing the test checklist"),
	"Logix%Tool Review Script": ('complete(system=_system, user="Shape kind: "', "Reviewing the script"),
	"Docu%Tool Write Schema": ("tools=_writer_tools", "Writing the form"),
	"Docu%Tool Review Schema": ("tools=_reviewer_tools", "Reviewing the schema"),
	"Docu%Tool Edit Field Property v2": (".complete(", "Editing the field"),
	"Docu%Tool Edit Client Script": (".complete(", "Writing the client script"),
	"Docu%Tool Write List Script": (".complete(", "Writing the list script"),
}

# AI Agent Configuration name -> thinking budget. Logix keeps the budget it has.
THINKING_BUDGETS = {"prosally": 4000, "Docu Agent": 1025}
ANSWER_ROOM = 4096


def execute():
	for pattern, (call, message) in STAGES.items():
		for name in frappe.get_all("Server Script", filters={"name": ["like", pattern]}, pluck="name"):
			_add_progress_line(name, call, message)
	for name, budget in THINKING_BUDGETS.items():
		if frappe.db.exists("AI Agent Configuration", name):
			_set_thinking_budget(name, budget)


def _add_progress_line(name: str, call: str, message: str) -> None:
	doc = frappe.get_doc("Server Script", name)
	lines = (doc.script or "").splitlines(keepends=True)
	if MARKER in "".join(lines):
		return
	hits = [i for i, line in enumerate(lines) if call in line]
	if len(hits) != 1:
		frappe.log_error(
			title="agents_publish_stage_progress_and_thinking: model call not found once",
			message=f"Server Script {name} does not carry the model call exactly once; it is left as it is.",
		)
		return
	line = lines[hits[0]]
	indent = line[: len(line) - len(line.lstrip())]
	lines.insert(hits[0], f'{indent}{IMPORT}\n{indent}{MARKER}"{message}")\n')
	doc.script = "".join(lines)
	doc.save(ignore_permissions=True)


def _set_thinking_budget(name: str, budget: int) -> None:
	"""Set the budget, keeping Max Tokens above it with room for the answer so the agent still saves."""
	values = {"thinking_budget_tokens": budget}
	max_tokens, agent_id = frappe.db.get_value("AI Agent Configuration", name, ["max_tokens", "agent_id"])
	if max_tokens and max_tokens <= budget:
		values["max_tokens"] = budget + ANSWER_ROOM
	frappe.db.set_value("AI Agent Configuration", name, values, update_modified=False)
	frappe.cache.delete_value(f"agent_config:{agent_id}")
