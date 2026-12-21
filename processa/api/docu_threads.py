# Copyright (c) 2026, one-fm and contributors
"""Docu threads: each chat with Docu is one Chat Conversation owned by the user and tied to a DocType."""

import frappe
from frappe import _
from frappe.utils import cint, cstr

from processa.ai_agent_conversations.chat_persistence import create_agent_conversation, save_user_message

DOCU_AGENT = "docu_agent"
MAX_PAGE = 100


@frappe.whitelist()
def list_threads(doctype: str, limit: int = 30) -> list:
	"""The current user's Docu threads on this DocType, latest activity first."""
	_require_login()
	if not doctype:
		return []
	return frappe.get_list(
		"Chat Conversation",
		filters={"owner": frappe.session.user, "reference_doctype": doctype, "is_eval": 0},
		fields=["name", "title", "creation", "last_updated", "status"],
		order_by="last_updated desc, creation desc",
		limit_page_length=min(cint(limit) or 30, MAX_PAGE),
	)


@frappe.whitelist()
def get_thread(doctype: str, thread: str, limit: int = MAX_PAGE, before: str | None = None) -> dict:
	"""One thread's messages with timestamps, oldest first; empty unless it is the caller's own on this DocType."""
	from processa.api.agui import conversation_history

	_require_login()
	if not belongs_to(thread, doctype):
		return {"thread": thread, "title": "", "messages": []}
	title = frappe.db.get_value("Chat Conversation", thread, "title")
	return {
		"thread": thread,
		"title": title or "",
		"messages": conversation_history(thread, limit=limit, before=before),
	}


@frappe.whitelist(methods=["POST"])
def append_message(doctype: str, message: str, thread: str | None = None) -> dict:
	"""Add the user's message to one of their threads on this DocType, or start a new thread when none is given."""
	_require_login()
	text = cstr(message).strip()
	if not doctype or not text:
		frappe.throw(_("A DocType and a message are required."))
	if thread:
		if not belongs_to(thread, doctype):
			frappe.throw(_("Not permitted"), frappe.PermissionError)
	else:
		thread = start_thread(doctype, text)
	return {"thread": thread, "message": save_user_message(thread, text)}


def start_thread(doctype: str, title: str) -> str:
	"""Create a Docu conversation for the current user and tie it to the DocType."""
	thread = create_agent_conversation(DOCU_AGENT, title=title[:140], user=frappe.session.user)
	link_thread(thread, doctype)
	return thread


def link_thread(thread: str, doctype: str | None) -> None:
	"""Record the DocType a conversation was opened on."""
	if doctype:
		frappe.db.set_value("Chat Conversation", thread, "reference_doctype", cstr(doctype)[:140])


def belongs_to(thread: str, doctype: str | None) -> bool:
	"""True when the thread is the current user's own and was opened on this DocType."""
	if not thread:
		return False
	row = frappe.db.get_value("Chat Conversation", thread, ["owner", "reference_doctype"], as_dict=True)
	return bool(row) and row.owner == frappe.session.user and (row.reference_doctype or "") == (doctype or "")


def _require_login() -> None:
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"), frappe.PermissionError)
