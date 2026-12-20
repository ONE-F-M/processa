# Copyright (c) 2026, one-fm and contributors
"""Acting on the cards a delegated step proposes in the ProsAlly chat: state, correction, field changes."""

import frappe
from frappe import _
from frappe.utils import cint

from processa.a2a.step_jobs import delegate_step
from processa.ai_agent_conversations.chat_persistence import save_user_message
from processa.api.docu import apply_field_properties
from processa.api.prosally_chat import ACTION_PATTERN, PROSALLY_AGENT, card_key


@frappe.whitelist(methods=["POST"])
def set_delegated_card_state(task: str, name: str, ordinal: int, action: str) -> dict:
	"""Save what the person did with a card a delegated step proposed."""
	if not ACTION_PATTERN.match(action or ""):
		frappe.throw(_("Unknown card action."))
	_save_state(_owned_task(task), name, cint(ordinal), action)
	return {"saved": True}


@frappe.whitelist(methods=["POST"])
def correct_card(task: str, name: str, ordinal: int, text: str, label: str = "") -> dict:
	"""Send the person's correction of a card to the agent of its step and mark the card replaced."""
	text = (text or "").strip()
	if not text:
		frappe.throw(_("Say what should change."))
	doc = _owned_task(task)
	payload = frappe.parse_json(doc.request_payload or "{}")
	parent = payload["parent_conversation"]
	agent = frappe.db.get_value("AI Agent Configuration", doc.agent_configuration, "agent_id")
	prosally = frappe.db.get_value("AI Agent Configuration", {"agent_id": PROSALLY_AGENT}, "name")
	correction = delegate_step(parent, agent, payload.get("context") or {}, text, payload.get("files"), prosally)
	save_user_message(parent, f"{label}: {text}" if label else text)
	_save_state(doc, name, cint(ordinal), "correct")
	return {"task": correction.name}


@frappe.whitelist(methods=["POST"])
def apply_field_changes(doctype: str, changes: str) -> list:
	"""Apply the field changes of a card after checking the person may write to the DocType."""
	frappe.has_permission(doctype, "write", throw=True)
	return apply_field_properties(doctype, frappe.parse_json(changes))


@frappe.whitelist()
def default_placement(doctypes: str) -> dict:
	"""The app and module of the first of these DocTypes that has one, for placing a new form."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))
	for name in frappe.parse_json(doctypes):
		module = frappe.db.get_value("DocType", name, "module")
		app = frappe.db.get_value("Module Def", module, "app_name") if module else None
		if app:
			return {"app": app, "module": module}
	return {"app": "", "module": ""}


def _owned_task(task: str):
	"""The A2A Task of a step handed over from a conversation the current user owns."""
	parent = frappe.db.get_value("A2A Task", task, "parent_conversation")
	if not parent or frappe.db.get_value("Chat Conversation", parent, "owner") != frappe.session.user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return frappe.get_doc("A2A Task", task)


def _save_state(doc, name: str, ordinal: int, action: str) -> None:
	result = frappe.parse_json(doc.result or "{}")
	result.setdefault("card_states", {})[card_key(name, ordinal)] = action
	doc.db_set("result", frappe.as_json(result), update_modified=False)
