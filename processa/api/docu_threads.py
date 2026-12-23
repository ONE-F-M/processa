# Copyright (c) 2026, one-fm and contributors
"""Docu thread history: the session user's past chats on one DocType.

A thread is one Chat Conversation with the Docu agent, stamped with the DocType it was about.
The chat panel reopens a thread through agui.conversation_history, which already checks the
owner and returns each message with its timestamp.
"""

import frappe
from frappe import _
from frappe.utils import cint

DOCU_AGENT = "docu_agent"
FIRST_MESSAGE_CHARS = 140
DEFAULT_PAGE_LENGTH = 20
MAX_PAGE_LENGTH = 100
# reference_doctype is a Data field; a longer value would fail the turn's write, so it is not linked.
MAX_DOCTYPE_LENGTH = 140


def thread_doctype(context: dict) -> str:
	"""The DocType a Docu turn is about, or "" when the turn names none (a DocType not yet named)."""
	doctype = context.get("doctype") if isinstance(context, dict) else None
	if not isinstance(doctype, str):
		return ""
	doctype = doctype.strip()
	return doctype if len(doctype) <= MAX_DOCTYPE_LENGTH else ""


def docu_mode() -> str:
	"""The agent_mode stamped on Docu conversations, read the same way create_agent_conversation stamps it."""
	from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import (
		get_agent_config,
	)

	return (get_agent_config(DOCU_AGENT) or {}).get("chat_mode_label") or DOCU_AGENT


@frappe.whitelist()
def list_threads(doctype: str, start: int = 0, page_length: int = DEFAULT_PAGE_LENGTH) -> list:
	"""The session user's Docu threads on one DocType, latest activity first, one page at a time.

	Each row is {name, title, first_message, started, last_activity}. Empty when there are none.
	A page shorter than page_length is the last one.
	"""
	_require_user()
	doctype = thread_doctype({"doctype": doctype})
	if not doctype:
		return []
	page_length = min(max(cint(page_length) or DEFAULT_PAGE_LENGTH, 1), MAX_PAGE_LENGTH)
	threads = frappe.get_list(
		"Chat Conversation",
		filters={
			"owner": frappe.session.user,
			"agent_mode": docu_mode(),
			"reference_doctype": doctype,
			"is_eval": 0,
		},
		fields=["name", "title", "creation", "last_updated"],
		order_by="last_updated desc, creation desc",
		start=max(cint(start), 0),
		page_length=page_length,
	)
	untitled = {_("New chat"), "New chat", ""}
	return [
		{
			"name": thread.name,
			"title": thread.title or "",
			# The title is the opening message already; only an untitled thread needs it read.
			"first_message": _first_message(thread.name) if (thread.title or "") in untitled else "",
			"started": str(thread.creation),
			"last_activity": str(thread.last_updated or thread.creation),
		}
		for thread in threads
	]


def not_own_thread(conversation: str) -> bool:
	"""True unless the conversation is the session user's own Docu conversation."""
	row = frappe.db.get_value("Chat Conversation", conversation, ["owner", "agent_mode"], as_dict=True)
	return not row or row.owner != frappe.session.user or row.agent_mode != docu_mode()


def link_thread(conversation: str, context: dict) -> bool:
	"""Stamp the DocType of this turn on the thread; True when it changed.

	A thread follows its DocType: one started before the DocType had a name takes the name Docu
	gives it, and a rename moves the thread with it. The panel only reopens a thread listed for the
	DocType it shows, so a turn never moves a thread to an unrelated DocType.
	"""
	doctype = thread_doctype(context)
	if not doctype or frappe.db.get_value("Chat Conversation", conversation, "reference_doctype") == doctype:
		return False
	frappe.db.set_value("Chat Conversation", conversation, "reference_doctype", doctype)
	return True


def _require_user() -> None:
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"), frappe.PermissionError)


def _first_message(thread: str) -> str:
	"""The opening user message of a thread, shortened.

	list_threads only passes threads it read with the session user as owner.
	"""
	text = frappe.db.get_value(
		"Chat Message",
		{"conversation": thread, "message_type": "User"},
		"text",
		order_by="creation asc",
	)
	return (text or "")[:FIRST_MESSAGE_CHARS]
