# Copyright (c) 2026, one-fm and contributors
"""Logix thread history: the session user's past chats on one Script Task.

A thread is one Chat Conversation with the Logix agent, stamped with the process model and the
Script Task it was about. The chat panel reopens a thread through agui.conversation_history,
which already checks the owner and returns each message with its timestamp.
"""

import frappe
from frappe import _
from frappe.utils import cint

LOGIX_AGENT = "logix_agent"
LOGIX_MODE = "Logix"
FIRST_MESSAGE_CHARS = 140
DEFAULT_PAGE_LENGTH = 20
MAX_PAGE_LENGTH = 100
# Both columns are Data fields; a longer value would fail the turn's write, so it is not linked.
MAX_SCOPE_LENGTH = 140


def thread_scope(context: dict) -> dict:
	"""The process model and Script Task a turn is about, or an empty dict when the turn names no Script Task.

	The Logix canvas sends both at the top level. Older clients only send its process_context,
	whose element_id is the Script Task's id in the map, so that is read as well.
	"""
	if not isinstance(context, dict):
		return {}
	process_context = context.get("process_context")
	if not isinstance(process_context, dict):
		process_context = {}
	process_model = context.get("process_model") or process_context.get("process_model")
	script_task_id = context.get("script_task_id") or process_context.get("element_id")
	if not (isinstance(process_model, str) and isinstance(script_task_id, str)):
		return {}
	process_model, script_task_id = process_model.strip(), script_task_id.strip()
	if not (process_model and script_task_id):
		return {}
	if len(process_model) > MAX_SCOPE_LENGTH or len(script_task_id) > MAX_SCOPE_LENGTH:
		return {}
	return {"process_model": process_model, "script_task_id": script_task_id}


@frappe.whitelist()
def list_threads(
	process_model: str, script_task_id: str, start: int = 0, page_length: int = DEFAULT_PAGE_LENGTH
) -> list:
	"""The session user's Logix threads on one Script Task, latest activity first, one page at a time.

	Each row is {name, title, first_message, started, last_activity}. Empty when there are none.
	A page shorter than page_length is the last one.
	"""
	_require_user()
	if not process_model or not script_task_id:
		return []
	page_length = min(max(cint(page_length) or DEFAULT_PAGE_LENGTH, 1), MAX_PAGE_LENGTH)
	threads = frappe.get_list(
		"Chat Conversation",
		filters={
			"owner": frappe.session.user,
			"agent_mode": LOGIX_MODE,
			"process_model": process_model,
			"script_task_id": script_task_id,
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
