# Copyright (c) 2026, one-fm and contributors
"""The ProsAlly chat on a diagram: its threads, the one to reopen, saved card states and delegated work.

A thread is one Chat Conversation with ProsAlly, stamped with the process and diagram it was about.
The chat panel reopens a thread through agui.conversation_history, which already checks the owner
and returns each message with its timestamp.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, get_datetime

PROSALLY_AGENT = "prosally_agent"
FIRST_MESSAGE_CHARS = 140
DEFAULT_PAGE_LENGTH = 20
MAX_PAGE_LENGTH = 100
OPEN_TASK_STATES = ("submitted", "working", "input-required")
ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
STEP_KEYS = ("element_id", "element_name")


@frappe.whitelist()
def resume_conversation(process: str, diagram: str) -> dict:
	"""The current user's ProsAlly thread on this diagram with the latest activity, open or closed; empty when there is none."""
	_require_user()
	if not process or not diagram:
		return {"conversation": ""}
	names = frappe.get_all(
		"Chat Conversation",
		filters=_thread_filters(process, diagram),
		pluck="name",
		order_by="last_updated desc, creation desc",
		limit=1,
	)
	return {"conversation": names[0] if names else ""}


@frappe.whitelist()
def list_threads(process: str, diagram: str, start: int = 0, page_length: int = DEFAULT_PAGE_LENGTH) -> list:
	"""The session user's ProsAlly threads on one diagram, latest activity first, one page at a time.

	Each row is {name, title, first_message, started, last_activity}. Empty when there are none.
	A page shorter than page_length is the last one.
	"""
	_require_user()
	if not process or not diagram:
		return []
	page_length = min(max(cint(page_length) or DEFAULT_PAGE_LENGTH, 1), MAX_PAGE_LENGTH)
	threads = frappe.get_list(
		"Chat Conversation",
		filters={**_thread_filters(process, diagram), "is_eval": 0},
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


def prosally_mode() -> str:
	"""The agent_mode stamped on ProsAlly conversations, read the same way create_agent_conversation stamps it."""
	from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import (
		get_agent_config,
	)

	return (get_agent_config(PROSALLY_AGENT) or {}).get("chat_mode_label") or PROSALLY_AGENT


def thread_diagram(context: dict) -> dict:
	"""The process and diagram a ProsAlly turn is about, or an empty dict when the turn names no diagram."""
	if not isinstance(context, dict):
		return {}
	process, diagram = context.get("process_name"), context.get("diagram_name")
	if not (isinstance(process, str) and isinstance(diagram, str)):
		return {}
	process, diagram = process.strip(), diagram.strip()
	# Both are Data fields; a longer value would fail the turn's write, so it is not linked.
	if not (process and diagram) or len(process) > 140 or len(diagram) > 140:
		return {}
	return {"process_name": process, "diagram_name": diagram}


def not_own_thread(conversation: str, context: dict) -> bool:
	"""True unless the conversation is the session user's own ProsAlly thread on the diagram of this turn.

	A thread not yet tied to a diagram is still the caller's to continue; it is tied on this turn.
	"""
	row = frappe.db.get_value(
		"Chat Conversation",
		conversation,
		["owner", "agent_mode", "process_name", "diagram_name"],
		as_dict=True,
	)
	if not row or row.owner != frappe.session.user or row.agent_mode != prosally_mode():
		return True
	scope = thread_diagram(context)
	linked = row.process_name and row.diagram_name
	return bool(scope and linked and (row.process_name, row.diagram_name) != tuple(scope.values()))


def link_thread(conversation: str, context: dict) -> None:
	"""Tie the thread to the diagram of this turn when it is not tied to one yet."""
	scope = thread_diagram(context)
	if not scope:
		return
	row = frappe.db.get_value(
		"Chat Conversation", conversation, ["process_name", "diagram_name"], as_dict=True
	)
	if row and not (row.process_name and row.diagram_name):
		frappe.db.set_value("Chat Conversation", conversation, scope)


def _thread_filters(process: str, diagram: str) -> dict:
	"""The threads of the session user on one diagram."""
	return {"owner": frappe.session.user, "process_name": process, "diagram_name": diagram}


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
