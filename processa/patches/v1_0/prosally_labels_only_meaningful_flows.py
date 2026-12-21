"""ProsAlly's generate and modify stages label a sequence flow only when the label carries meaning.

Adds a flow-labelling section to the node types and flow rules skill that both stages append.
Idempotent: a skill that already has the section, or a site without the skill, is left alone.
"""

import frappe

from processa.patches.v1_0.prosally_stage_skills import NODE_FLOW_SKILL

LABEL_HEADING = "## Flow labels"
LABEL_RULES = """## Flow labels
Give a flow a "name" only when the name carries meaning.

- Label every outgoing flow of an exclusiveGateway or inclusiveGateway with the condition it stands for, for example "Weekend" and "Weekday" after "Is Weekend?". Keep the "condition" and "default" on those flows as the flow rules above require.
- Label a default or conditional flow when its condition is not obvious from the element it leads to.
- Leave "name" out of every other flow: a flow between consecutive tasks or events, and a flow into a joining gateway.
- Never label a plain flow with the state the previous step produced ("Created", "Draft Set", "Completed", "Pending Set") or with a verb ("Confirm").
"""


def execute():
	body = frappe.db.get_value("AI Skill", NODE_FLOW_SKILL, "body")
	if body is None or LABEL_HEADING in body:
		return
	frappe.db.set_value("AI Skill", NODE_FLOW_SKILL, "body", body.rstrip("\n") + "\n\n" + LABEL_RULES)
