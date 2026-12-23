"""ProsAlly's generate and modify stages label a sequence flow only when the label carries meaning.

Adds a flow-labelling section to the node types and flow rules skill that both stages append, drops the
names from the plain flows in the generator's worked IR example, rewords the IR schema's flow "name" line, and
gives each stage prompt an "ARROW LABELS" rule that agrees with the skill on rework loops (adding it where the
prompt has none). Idempotent: text that is already changed, or that is not there in the expected form, is left
alone.
"""

import frappe

from processa.patches.v1_0.prosally_stage_skills import AGENT_ID, NODE_FLOW_SKILL

LABEL_HEADING = "## Flow labels"
LABEL_RULES = """## Flow labels
Give a flow a "name" only when the name carries meaning.

- Label every outgoing flow of an exclusiveGateway or inclusiveGateway with the condition it stands for, for example "Weekend" and "Weekday" after "Is Weekend?". Keep the "condition" and "default" on those flows as the flow rules above require.
- Label a default or conditional flow when its condition is not obvious from the element it leads to.
- In a rework or re-check loop, the label goes on the gateway branch that sends the work back, for example "Rejected" or "Fail". The flow that returns from the rework step into the joining gateway has no name.
- Leave "name" out of every other flow: a flow between consecutive tasks or events, and a flow into a joining gateway.
- Never label a plain flow with the state the previous step produced ("Created", "Draft Set", "Completed", "Pending Set") or with a verb ("Confirm").
"""

# The generator's worked IR example, as seed_agent_prompts wrote it: every plain flow carries a name.
EXAMPLE_LABELLED = (
	'    { "from": "start",          "to": "task_fill",       "name": "Begin" },\n'
	'    { "from": "task_fill",      "to": "task_review",     "name": "Submitted" },\n'
	'    { "from": "task_review",    "to": "gw_decision",     "name": "Decided" },\n'
	'    { "from": "gw_decision",    "to": "task_notify_ok",  "name": "Yes", "condition": "approved == true" },\n'
	'    { "from": "gw_decision",    "to": "task_notify_rej", "name": "No",  "default": true },\n'
	'    { "from": "task_notify_ok", "to": "end_approved",    "name": "Done" },\n'
	'    { "from": "task_notify_rej","to": "end_rejected",    "name": "Done" }\n'
)
# The same example with names only on the gateway branches.
EXAMPLE_UNLABELLED = (
	'    { "from": "start",          "to": "task_fill" },\n'
	'    { "from": "task_fill",      "to": "task_review" },\n'
	'    { "from": "task_review",    "to": "gw_decision" },\n'
	'    { "from": "gw_decision",    "to": "task_notify_ok",  "name": "Yes", "condition": "approved == true" },\n'
	'    { "from": "gw_decision",    "to": "task_notify_rej", "name": "No",  "default": true },\n'
	'    { "from": "task_notify_ok", "to": "end_approved" },\n'
	'    { "from": "task_notify_rej","to": "end_rejected" }\n'
)

# A stage prompt "ARROW LABELS" rule that asks for a label on rework loops, and its wording to agree with the skill.
REWORK_RULE_OLD = "Label only gateway outcomes and rework loops."
REWORK_RULE_NEW = (
	"Label only gateway outcomes. In a rework loop the label goes on the gateway branch that sends the work "
	"back; the arrow returning into the joining gateway has no name."
)

# The same rule as the IR schema's description of a flow "name": as seed_agent_prompts wrote it, and as
# a hand edit on a stage prompt worded it.
SCHEMA_NAME_SEEDED = "Optional label on the arrow"
SCHEMA_NAME_OLD = "Only on a gateway outcome or a rework loop; leave every other arrow unnamed"
SCHEMA_NAME_NEW = (
	"Only on a gateway outcome, including the branch that sends work back in a rework loop; "
	"leave every other arrow unnamed"
)

# The rule itself, for a stage prompt that has no "ARROW LABELS" section yet.
ARROW_LABELS_HEADING = "=== ARROW LABELS ==="
ARROW_LABELS_SECTION = (
	ARROW_LABELS_HEADING
	+ "\n"
	+ REWORK_RULE_NEW
	+ " An arrow between two steps, or from a step to an event, has no name."
)

STAGE_EDITS = {
	"process_generator": (
		(EXAMPLE_LABELLED, EXAMPLE_UNLABELLED),
		(REWORK_RULE_OLD, REWORK_RULE_NEW),
		(SCHEMA_NAME_SEEDED, SCHEMA_NAME_NEW),
		(SCHEMA_NAME_OLD, SCHEMA_NAME_NEW),
	),
	"modifier": (
		(REWORK_RULE_OLD, REWORK_RULE_NEW),
		(SCHEMA_NAME_SEEDED, SCHEMA_NAME_NEW),
		(SCHEMA_NAME_OLD, SCHEMA_NAME_NEW),
	),
}


def execute():
	_add_label_rules()
	config = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if not config:
		return
	for sub_agent_id, edits in STAGE_EDITS.items():
		_edit_sub_prompt(config, sub_agent_id, edits)


def _add_label_rules():
	body = frappe.db.get_value("AI Skill", NODE_FLOW_SKILL, "body")
	if body is None or LABEL_HEADING in body:
		return
	frappe.db.set_value("AI Skill", NODE_FLOW_SKILL, "body", body.rstrip("\n") + "\n\n" + LABEL_RULES)


def _edit_sub_prompt(config: str, sub_agent_id: str, edits: tuple):
	row = frappe.db.get_value(
		"AI Agent Sub Prompt", {"parent": config, "sub_agent_id": sub_agent_id}, ["name", "prompt_text"]
	)
	if not row:
		return
	text = with_arrow_labels_section(with_edits(row[1] or "", edits))
	if text != row[1]:
		frappe.db.set_value("AI Agent Sub Prompt", row[0], "prompt_text", text, update_modified=False)


def with_edits(text: str, edits: tuple) -> str:
	"""text with each (old, new) applied where old occurs exactly once; any other edit is skipped."""
	for old, new in edits:
		if text.count(old) == 1:
			text = text.replace(old, new, 1)
	return text


def with_arrow_labels_section(text: str) -> str:
	"""text with the "ARROW LABELS" section added at the end, unless it is empty or already has one."""
	if not text.strip() or ARROW_LABELS_HEADING in text:
		return text
	return text.rstrip("\n") + "\n\n" + ARROW_LABELS_SECTION
