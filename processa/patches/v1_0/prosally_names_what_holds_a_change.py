# Copyright (c) 2026, one-fm and contributors
"""ProsAlly edits an annotated map in place, and names each element that holds a change back."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID

MAP_EDITS = (
	(
		"(?:boundaryEvent|dataStoreReference)",
		"(?:boundaryEvent|dataStoreReference|textAnnotation|eventBasedGateway)",
	),
	(
		'\treturn xml_to_ir(ET.tostring(root, encoding="unicode"))\n',
		"\t# The copy reads an event gateway as a plain one; write_edit keeps the original's kind.\n"
		'\tfor gateway in root.iter(bpmn + "eventBasedGateway"):\n'
		'\t\tgateway.tag = bpmn + "exclusiveGateway"\n'
		'\treturn xml_to_ir(ET.tostring(root, encoding="unicode"))\n',
	),
	(
		'element.tag = bpmn + node["type"]\n',
		'if node["type"] != old_nodes.get(node_id, {}).get("type"):\n\t\t\telement.tag = bpmn + node["type"]\n',
	),
	(
		'fixed = {e.get("id") for e in process if e.tag in (bpmn + "boundaryEvent", bpmn + "dataStoreReference")}',
		'kept = ("boundaryEvent", "dataStoreReference", "textAnnotation", "association")\n'
		'\t\tfixed = {e.get("id") for e in process if e.tag in [bpmn + tag for tag in kept]}',
	),
)

REPLY_EDITS = (
	(
		'return _element_words().get(kind, "the element") + (" " + quoted(name) if name else "")',
		'kind_words = "".join(" " + c.lower() if c.isupper() else c for c in kind)\n'
		'\tword = _element_words().get(kind) or "the " + kind_words\n'
		'\treturn word + (" " + quoted(name) if name else "")',
	),
	(
		'which the request did not ask for.").format(\n\t\t\t\t\t_element_label(kind, name)',
		'which the request did not ask for.").format(\n\t\t\t\t\t_element_label(kind, name or elem_id)',
	),
	(
		'the change also alters {0}.").format(\n\t\t\t\t\t_element_label(kind, name)',
		'the change also alters {0}.").format(\n\t\t\t\t\t_element_label(kind, name or elem_id)',
	),
	(
		"\treturn problems\n\n\ndef _changed_but_not_named",
		"\treturn list(dict.fromkeys(problems))\n\n\ndef _changed_but_not_named",
	),
)

TOOL_EDITS = (
	(
		"Shall I try the change again? You can also say it differently",
		"Shall I try the change again? To drop something listed as added, say to leave it out. "
		"You can also say it differently",
	),
)


def execute():
	if not frappe.db.exists("AI Agent Configuration", {"agent_id": AGENT_ID}):
		return
	apply_edits("Server Script", "ProsAlly: Lib Map XML", "script", MAP_EDITS, "|textAnnotation|")
	apply_edits("Server Script", "ProsAlly: Lib Replies", "script", REPLY_EDITS, "name or elem_id")
	apply_edits(
		"Server Script", "ProsAlly \u2013 Tool Modify Process v2", "script", TOOL_EDITS, "say to leave it out"
	)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")
