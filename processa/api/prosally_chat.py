# Copyright (c) 2026, one-fm and contributors
"""Reopening the ProsAlly chat on a diagram: the conversation to resume, saved card states and delegated work."""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_datetime

from processa.ai_agent_conversations.chat_persistence import (
	create_agent_conversation,
	save_bot_message,
	save_user_message,
)

PROSALLY_AGENT = "prosally_agent"
DEFAULT_THREAD_PAGE = 20
MAX_THREAD_PAGE = 100
TITLE_CHARS = 140
MESSAGE_SAVERS = {"user": save_user_message, "assistant": save_bot_message}
OPEN_TASK_STATES = ("submitted", "working", "input-required")
ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
STEP_KEYS = ("element_id", "element_name")


@frappe.whitelist()
def resume_conversation(process: str, diagram: str) -> dict:
	"""The current user's newest ProsAlly conversation on this diagram, open or closed; empty when there is none."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))
	if not process or not diagram:
		return {"conversation": ""}
	names = frappe.get_all(
		"Chat Conversation",
		filters={"owner": frappe.session.user, "process_name": process, "diagram_name": diagram},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	return {"conversation": names[0] if names else ""}


@frappe.whitelist()
def list_threads(
	process: str, diagram: str, start: int = 0, page_length: int = DEFAULT_THREAD_PAGE
) -> dict:
	"""The current user's ProsAlly threads on this diagram, latest activity first, one page.

	Each thread carries its start date, last activity, a title and its first user message.
	"""
	if not process or not diagram:
		return {"threads": [], "total": 0}
	filters = _thread_filters(process, diagram)
	rows = frappe.get_list(
		"Chat Conversation",
		filters=filters,
		fields=["name", "title", "creation", "last_updated"],
		order_by="last_updated desc, creation desc",
		limit_start=max(0, cint(start)),
		limit_page_length=max(1, min(cint(page_length) or DEFAULT_THREAD_PAGE, MAX_THREAD_PAGE)),
	)
	first_messages = _first_messages([row.name for row in rows])
	threads = [
		{
			"name": row.name,
			"title": row.title or first_messages.get(row.name, "")[:TITLE_CHARS],
			"first_message": first_messages.get(row.name, ""),
			"started": str(row.creation),
			"last_activity": str(row.last_updated or row.creation),
		}
		for row in rows
	]
	return {"threads": threads, "total": frappe.db.count("Chat Conversation", filters)}


@frappe.whitelist()
def thread_messages(thread: str, process: str, diagram: str) -> dict:
	"""The messages of one of the current user's threads on this diagram, oldest first, each with its timestamp."""
	_own_thread(thread, process, diagram)
	rows = frappe.get_list(
		"Chat Message",
		filters={"conversation": thread, "message_type": ["in", ["User", "Bot"]]},
		fields=["name", "message_type", "text", "creation"],
		order_by="creation asc",
		limit_page_length=0,
	)
	messages = [
		{
			"message": row.name,
			"role": "user" if row.message_type == "User" else "assistant",
			"content": row.text or "",
			"timestamp": str(row.creation),
		}
		for row in rows
	]
	return {"thread": thread, "messages": messages}


@frappe.whitelist(methods=["POST"])
def create_thread(process: str, diagram: str, title: str = "") -> dict:
	"""Start a new ProsAlly thread for the current user on this diagram."""
	if not process or not diagram:
		frappe.throw(_("A process and a diagram are required."))
	thread = create_agent_conversation(
		PROSALLY_AGENT,
		title=title or _("New chat"),
		user=frappe.session.user,
		commit=False,
	)
	frappe.db.set_value("Chat Conversation", thread, {"process_name": process, "diagram_name": diagram})
	return {"thread": thread}


@frappe.whitelist(methods=["POST"])
def append_messages(thread: str, process: str, diagram: str, messages: str) -> dict:
	"""Add messages to one of the current user's threads; messages is a JSON list of {role, content}.

	The role is user or assistant. Each message is stamped with the time it is saved.
	"""
	_own_thread(thread, process, diagram)
	entries = frappe.parse_json(messages)
	valid = isinstance(entries, list) and entries
	if not valid or any(not isinstance(e, dict) or e.get("role") not in MESSAGE_SAVERS for e in entries):
		frappe.throw(_("Messages must be a list of objects with the role user or assistant."))
	return {"messages": [MESSAGE_SAVERS[e["role"]](thread, cstr(e.get("content"))) for e in entries]}


def _thread_filters(process: str, diagram: str) -> dict:
	"""The threads of the session user on one diagram; every thread read or written goes through this scope."""
	return {"owner": frappe.session.user, "process_name": process, "diagram_name": diagram}


def _own_thread(thread: str, process: str, diagram: str) -> None:
	"""Refuse a thread that is not the session user's or belongs to another diagram."""
	if not (thread and frappe.db.exists("Chat Conversation", {"name": thread, **_thread_filters(process, diagram)})):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _first_messages(threads: list) -> dict:
	"""The first user message of each thread, keyed by thread."""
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
		first.setdefault(row.conversation, row.text or "")
	return first


@frappe.whitelist(methods=["POST"])
def set_card_state(message: str, name: str, ordinal: int, action: str) -> dict:
	"""Save what the user did with a card on the Chat Message that carries it."""
	if not ACTION_PATTERN.match(action or ""):
		frappe.throw(_("Unknown card action."))
	conversation = frappe.db.get_value("Chat Message", message, "conversation")
	if not conversation or frappe.db.get_value("Chat Conversation", conversation, "owner") != frappe.session.user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	metadata = frappe.parse_json(frappe.db.get_value("Chat Message", message, "metadata") or "{}")
	metadata.setdefault("card_states", {})[card_key(name, cint(ordinal))] = action
	frappe.db.set_value("Chat Message", message, "metadata", frappe.as_json(metadata))
	return {"saved": True}


def card_key(name: str, ordinal: int) -> str:
	"""The key of the nth card of this name in one reply."""
	return f"{name}#{ordinal}"


def running_delegations(conversation: str) -> bool:
	"""True while a step handed over from this conversation is queued or running."""
	return bool(
		frappe.db.exists("A2A Task", {"parent_conversation": conversation, "state": ["in", OPEN_TASK_STATES]})
	)


def conversation_chain(conversation: str) -> list:
	"""This conversation and the owner's earlier ones on the same diagram, oldest first."""
	process, diagram, owner, creation = frappe.db.get_value(
		"Chat Conversation", conversation, ["process_name", "diagram_name", "owner", "creation"]
	) or (None, None, None, None)
	if not (process and diagram):
		return [conversation]
	return frappe.get_all(
		"Chat Conversation",
		filters={"owner": owner, "process_name": process, "diagram_name": diagram, "creation": ["<=", creation]},
		pluck="name",
		order_by="creation asc",
	)


def work_entries(chain: list, start, end=None) -> list:
	"""The steps handed over from these conversations that began from start up to end, for the transcript."""
	start = get_datetime(start)
	end = get_datetime(end) if end else None
	rows = frappe.get_all(
		"A2A Task",
		filters={"parent_conversation": ["in", chain], "creation": [">=", start]},
		fields=[
			"name",
			"creation",
			"state",
			"error_message",
			"completed_at",
			"event_log",
			"request_payload",
			"agent_configuration",
			"result",
		],
		order_by="creation asc",
	)
	rows = [row for row in rows if not end or row.creation < end]
	agents = dict(
		frappe.get_all(
			"AI Agent Configuration",
			filters={"name": ["in", [row.agent_configuration for row in rows if row.agent_configuration]]},
			fields=["name", "agent_id"],
			as_list=True,
		)
	)
	return [_work_entry(row, agents.get(row.agent_configuration, "")) for row in rows]


def _work_entry(row, agent: str) -> dict:
	payload = frappe.parse_json(row.request_payload or "{}")
	step = payload.get("context") or {}
	elapsed = (row.completed_at - row.creation).total_seconds() * 1000 if row.completed_at else None
	return {
		"role": "work",
		"task": row.name,
		"agent": agent,
		"step": {key: step.get(key) or "" for key in STEP_KEYS},
		"brief": payload.get("instruction") or "",
		"state": row.state,
		"reason": row.error_message or "",
		"elapsed_ms": int(elapsed) if elapsed is not None else None,
		"event_log": frappe.parse_json(row.event_log or "[]"),
		"proposals": task_proposals(row.result),
		"timestamp": str(row.creation),
	}


def task_proposals(result: str | None) -> list:
	"""The cards a finished step proposed, each with the state the person left it in."""
	result = frappe.parse_json(result or "{}")
	states = result.get("card_states") or {}
	seen: dict = {}
	cards = []
	for proposal in result.get("proposals") or []:
		name = proposal["name"]
		ordinal = seen[name] = seen.get(name, -1) + 1
		cards.append({**proposal, "ordinal": ordinal, "state": states.get(card_key(name, ordinal)) or ""})
	return cards
