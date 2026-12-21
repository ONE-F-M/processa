# Copyright (c) 2026, one-fm and contributors
"""Logix thread history: the session user's past chats on one Script Task and the messages of each."""

import frappe
from frappe import _

LOGIX_AGENT = "logix_agent"
LOGIX_MODE = "Logix"
FIRST_MESSAGE_CHARS = 140


def thread_scope(context: dict) -> dict:
	"""The process model and Script Task a turn is about, or an empty dict when the turn names no Script Task."""
	process_model = context.get("process_model") or (context.get("process_context") or {}).get("process_model")
	script_task_id = context.get("script_task_id")
	if not (process_model and script_task_id):
		return {}
	return {"process_model": process_model, "script_task_id": script_task_id}


@frappe.whitelist()
def list_threads(process_model: str, script_task_id: str) -> list:
	"""The session user's Logix threads on one Script Task, latest activity first.

	Each row is {name, title, first_message, started, last_activity}. Empty when there are none.
	"""
	_require_user()
	if not process_model or not script_task_id:
		return []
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
	)
	first = _first_messages([thread.name for thread in threads])
	return [
		{
			"name": thread.name,
			"title": thread.title or "",
			"first_message": first.get(thread.name, ""),
			"started": str(thread.creation),
			"last_activity": str(thread.last_updated or thread.creation),
		}
		for thread in threads
	]


@frappe.whitelist()
def get_thread_messages(thread: str) -> dict:
	"""One of the session user's Logix threads with its messages in date order.

	Returns {name, title, process_model, script_task_id, messages}, each message
	{message, role, content, timestamp}. Another user's or an unknown thread is refused.
	"""
	_require_user()
	row = frappe.db.get_value(
		"Chat Conversation",
		thread,
		["name", "title", "process_model", "script_task_id", "owner"],
		as_dict=True,
	)
	if not row or row.owner != frappe.session.user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	messages = frappe.get_list(
		"Chat Message",
		filters={"conversation": thread, "message_type": ["in", ["User", "Bot"]]},
		fields=["name", "message_type", "text", "creation"],
		order_by="creation asc, name asc",
		limit_page_length=0,
	)
	return {
		"name": row.name,
		"title": row.title or "",
		"process_model": row.process_model or "",
		"script_task_id": row.script_task_id or "",
		"messages": [
			{
				"message": message.name,
				"role": "user" if message.message_type == "User" else "assistant",
				"content": message.text or "",
				"timestamp": str(message.creation),
			}
			for message in messages
		],
	}


def _require_user() -> None:
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))


def _first_messages(threads: list) -> dict:
	"""The opening user message of each thread, shortened."""
	if not threads:
		return {}
	first: dict = {}
	for row in frappe.get_list(
		"Chat Message",
		filters={"conversation": ["in", threads], "message_type": "User"},
		fields=["conversation", "text"],
		order_by="creation asc",
		limit_page_length=0,
	):
		first.setdefault(row.conversation, (row.text or "")[:FIRST_MESSAGE_CHARS])
	return first
