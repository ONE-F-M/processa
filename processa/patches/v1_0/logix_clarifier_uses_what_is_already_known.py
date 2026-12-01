# Copyright (c) 2026, one-fm and contributors
"""Logix's clarifier sees the process facts and earlier turns and does not ask what they already answer."""

import frappe

MODEL_NAME = "Logix – Script Task Agent"
CLARIFIER_ID = "logix_clarifier"
ANCHOR = "User request: {{ user_request }}"
MARKER = "Known about this request"
KNOWN_BLOCK = (
	"{% set t = get_turn(instance.context_docname) %}"
	"{% if t.process_context %}Known about this request: "
	"{% for k, v in t.process_context.items() %}{% if v %}{{ k }}={{ v }}; {% endif %}{% endfor %}&#10;{% endif %}"
	"{% if t.chat_history %}Earlier in this conversation:&#10;"
	"{% for m in t.chat_history[-6:] %}{{ m.role }}: {{ m.content }}&#10;{% endfor %}{% endif %}"
)
RULE_OLD = "- One question only."
RULE_NEW = (
	"- One question only.\n"
	"- Read the known facts and the earlier conversation first. Never ask something they already answer, "
	"and never ask the same question twice."
)


def execute():
	xml = frappe.db.get_value("BPMN Process Model", MODEL_NAME, "bpmn_xml") or ""
	if clarify(xml) != xml:
		frappe.db.set_value("BPMN Process Model", MODEL_NAME, "bpmn_xml", clarify(xml))
		from processa.api.deploy import compile_process_model

		compile_process_model(MODEL_NAME)
	name = frappe.db.get_value("AI Agent Configuration", {"agent_id": CLARIFIER_ID}, "name")
	prompt = frappe.db.get_value("AI Agent Configuration", name, "system_prompt") if name else ""
	if prompt and system_prompt(prompt) != prompt:
		frappe.db.set_value("AI Agent Configuration", name, "system_prompt", system_prompt(prompt))


def clarify(xml: str) -> str:
	"""The map whose clarify prompt carries the known facts and earlier turns."""
	start = xml.find('<bpmn:serviceTask id="clarify"')
	end = xml.find("</bpmn:serviceTask>", start)
	anchor = xml.find(ANCHOR, start)
	if start < 0 or anchor < 0 or anchor > end or MARKER in xml[start:end]:
		return xml
	return xml[:anchor] + KNOWN_BLOCK + xml[anchor:]


def system_prompt(prompt: str) -> str:
	"""The clarifier prompt with the do-not-ask-twice rule."""
	return prompt if RULE_NEW in prompt else prompt.replace(RULE_OLD, RULE_NEW)
