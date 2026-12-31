# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""The shared AG-UI chat endpoint (WI-001670).

Every chat message — for any agent — goes through this one door and the
reply streams back as standard AG-UI events over Server-Sent Events. The
frontend consumes it with EventSource (GET), exactly as the Lumina page
consumes its stream today; returning a werkzeug Response from a whitelisted
method is the same production-proven pattern as lumina.stream_message.

Agent resolution, permission checks (allowed_roles), PII screening and
runner selection all live in invoke_agent — this module only owns transport.
"""

import frappe
from frappe import _
from werkzeug.wrappers import Response

from processa.ai_agent_conversations.agui.stream import WORK_BLOCK_AGENT, agent_event_stream


@frappe.whitelist()
def stream_agent_turn(
	agent_id: str,
	message: str,
	conversation: str = None,
	context: str = None,
	client_message_id: str = None,
):
	"""Stream one agent turn as AG-UI events (SSE).

	Args:
	    agent_id: AI Agent Configuration.agent_id to run.
	    message: the user's input for this turn.
	    conversation: existing Chat Conversation to continue; created from
	        the agent's configuration when omitted (WI-001619 path).
	    context: optional JSON dict merged into the turn payload
	        (editor state, dialog grounding, etc.). For Docu, ``doctype`` names
	        the thread's DocType (the thread follows it when Docu names or
	        renames it); another user's conversation starts a new thread.
	        For ProsAlly, ``process_name`` and ``diagram_name`` name the thread's
	        diagram; a conversation from another user or diagram starts a new one.
	    client_message_id: id minted by the client for this message. A retry
	        carrying the same id replays the first reply instead of running the
	        agent again.

	Returns:
	    text/event-stream response: RunStarted → content events →
	    RunFinished (RunError before the terminal event on failure).
	"""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	parsed_context = frappe.parse_json(context) if context else {}

	if conversation and (
		_not_this_prosally_thread(conversation, agent_id, parsed_context)
		or _on_another_script_task(conversation, agent_id, parsed_context)
		or _not_this_docu_thread(conversation, agent_id, parsed_context)
	):
		conversation = ""
	if not conversation:
		from processa.ai_agent_conversations.chat_persistence import create_agent_conversation

		conversation = create_agent_conversation(
			agent_id, title=(message or _("New chat"))[:140], user=frappe.session.user
		)
		_link_to_diagram(conversation, agent_id, parsed_context)
		_link_to_script_task(conversation, agent_id, parsed_context)
		_link_to_doctype(conversation, agent_id, parsed_context)
		# EventSource turns are separate GET requests; commit so the next
		# turn (and any parallel reader) sees the conversation immediately.
		frappe.db.commit()
	else:
		# A Docu thread follows its DocType once Docu names or renames it, and a ProsAlly thread
		# not tied to a diagram yet is tied to this one; the turn's own save commits both.
		_link_to_doctype(conversation, agent_id, parsed_context)
		_link_to_diagram(conversation, agent_id, parsed_context)

	return Response(
		agent_event_stream(
			agent_id, message, conversation, parsed_context, client_message_id=client_message_id
		),
		mimetype="text/event-stream",
		headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
	)


def _not_this_prosally_thread(conversation: str, agent_id: str, context: dict) -> bool:
	"""True for a ProsAlly turn on a conversation that is not the caller's own thread on this diagram: it starts a new one."""
	from processa.api.prosally_chat import PROSALLY_AGENT, not_own_thread

	return agent_id == PROSALLY_AGENT and not_own_thread(conversation, context)


def _not_this_docu_thread(conversation: str, agent_id: str, context: dict) -> bool:
	"""True for a Docu turn on a conversation that is not the caller's own Docu thread: the message starts a new one."""
	from processa.api.docu_threads import DOCU_AGENT, not_own_thread

	return agent_id == DOCU_AGENT and not_own_thread(conversation)


def _link_to_doctype(conversation: str, agent_id: str, context: dict) -> bool:
	"""Record the DocType a Docu thread is about so it is listed there; True when that changed."""
	from processa.api.docu_threads import DOCU_AGENT, link_thread

	return agent_id == DOCU_AGENT and link_thread(conversation, context)


def _link_to_diagram(conversation: str, agent_id: str, context: dict) -> None:
	"""Record the process and diagram a ProsAlly thread belongs to so it is listed there and can be reopened."""
	from processa.api.prosally_chat import PROSALLY_AGENT, link_thread

	if agent_id == PROSALLY_AGENT:
		link_thread(conversation, context)


def _on_another_script_task(conversation: str, agent_id: str, context: dict) -> bool:
	"""True for a Logix conversation not linked to the Script Task this turn is about: the message starts a new thread."""
	from processa.api.logix_threads import LOGIX_AGENT, thread_scope

	scope = thread_scope(context)
	if agent_id != LOGIX_AGENT or not scope:
		return False
	row = frappe.db.get_value("Chat Conversation", conversation, ["process_model", "script_task_id"], as_dict=True)
	return bool(row and (row.process_model, row.script_task_id) != (scope["process_model"], scope["script_task_id"]))


def _link_to_script_task(conversation: str, agent_id: str, context: dict) -> None:
	"""Record the process model and Script Task a Logix thread belongs to so its history can be listed."""
	from processa.api.logix_threads import LOGIX_AGENT, thread_scope

	scope = thread_scope(context)
	if agent_id == LOGIX_AGENT and scope:
		frappe.db.set_value("Chat Conversation", conversation, scope)


@frappe.whitelist()
def turn_status(conversation: str, client_message_id: str) -> dict:
	"""Where a turn stands after its stream dropped: running, done with its replies, or lost.

	The turn keeps running on the worker when the browser loses the stream, so the reply is read from the transcript.
	"""
	from processa.ai_agent_conversations.chat_persistence import load_history
	from processa.processa_engine.agent_runtime import turn_signal

	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	if not load_history(conversation, limit=1):
		return {"state": "lost"}

	asked = frappe.db.get_value(
		"Chat Message",
		{"conversation": conversation, "client_message_id": client_message_id, "message_type": "User"},
		"creation",
	)
	if not asked:
		return {"state": "lost"}

	instance = frappe.db.get_value(
		"BPMN Process Instance",
		{"context_doctype": "Chat Conversation", "context_docname": conversation},
		"name",
		order_by="creation desc",
	)
	if instance and turn_signal.ai_job_running(instance):
		return {"state": "running"}

	replies = _replies_after(conversation, asked)
	if not replies:
		return {"state": "lost"}
	return {"state": "done", "replies": replies}


def _replies_after(conversation: str, asked) -> list:
	"""The Bot messages written after *asked* and before the next User message, with the events each replays.

	The caller has checked the conversation is the user's, so rows are read without a permission filter.
	"""
	filters = {"conversation": conversation, "message_type": ["in", ["User", "Bot"]], "creation": [">", asked]}
	replies = []
	for row in frappe.get_all(
		"Chat Message", filters=filters, fields=["name", "message_type", "text", "metadata"], order_by="creation asc"
	):
		if row.message_type == "User":
			break
		replies.append(
			{
				"message": row.name,
				"text": row.text or "",
				"events": _replayed_events(frappe.parse_json(row.metadata) if row.metadata else {}),
			}
		)
	return replies


@frappe.whitelist()
def conversation_history(conversation: str, limit: int = 30, before: str = None) -> list:
	"""Prior turns for the shared panel's resume-or-create lifecycle
	(WI-001672). load_history already enforces owner-only access — an
	unknown or foreign conversation reads as empty, never as an error.

	Each assistant turn carries the ``events`` it produced while streaming, so a
	reopened conversation shows the cards and option buttons it showed the first
	time. They are rebuilt here by replaying the same translators the live
	stream uses over the stored result — one definition of what a reply renders
	as, rather than a second one in the browser that drifts from it.

	``before`` pages backwards: pass the oldest message already on screen and
	the previous page comes back. A page shorter than ``limit`` is the end.
	"""
	from frappe.utils import cint, get_datetime

	from processa.api.prosally_chat import work_entries
	from processa.ai_agent_conversations.chat_persistence import load_history

	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))
	if frappe.db.get_value("Chat Conversation", conversation, "owner") != frappe.session.user:
		return []

	# One thread only: a ProsAlly thread never shows another conversation's messages.
	chain = [conversation]
	messages = load_history(conversation, limit=min(cint(limit) or 30, 100), before=before, chain=chain)
	notes = _chain_notes(chain, messages)
	own_work = []
	for message in messages:
		metadata = message.pop("metadata", None) or {}
		if metadata.get("work_log"):
			own_work.append(_own_work_entry(message, metadata["work_log"]))
		message["events"] = _replayed_events(metadata) if message["role"] == "assistant" else []
		message["notes"] = notes.get(message["message"], [])
	if not messages:
		return messages
	end = frappe.db.get_value("Chat Message", before, "creation") if before else None
	work = work_entries(chain, messages[0]["timestamp"], end)
	# The sort is stable, so an own-turn block stays ahead of the reply that shares its time.
	return sorted(own_work + messages + work, key=lambda entry: get_datetime(entry["timestamp"]))


def _own_work_entry(message: dict, work_log: dict) -> dict:
	"""The stored steps of ProsAlly's own turn, in the shape of a delegated step's work entry."""
	return {
		"role": "work",
		"task": f"own-{message['message']}",
		"agent": WORK_BLOCK_AGENT,
		"state": "completed",
		"elapsed_ms": work_log.get("elapsed_ms"),
		"event_log": work_log.get("event_log") or [],
		"proposals": [],
		"timestamp": message["timestamp"],
	}


def _chain_notes(chain: list, messages: list) -> dict:
	"""Working notes for each conversation of the chain, from the replies it holds."""
	owner = {
		row.name: row.conversation
		for row in frappe.get_all(
			"Chat Message", filters={"name": ["in", [m["message"] for m in messages]]}, fields=["name", "conversation"]
		)
	}
	notes = {}
	for conversation in chain:
		held = [m for m in messages if owner.get(m["message"]) == conversation]
		notes.update(_working_notes(conversation, held))
	return notes


def _working_notes(conversation: str, messages: list) -> dict:
	"""What the agent said before each tool call, keyed by the reply it led to.

	load_history has checked the conversation is the caller's, so runs are read without a permission filter.
	"""
	from frappe.utils import get_datetime

	windows = []
	for i, message in enumerate(messages):
		if message["role"] != "assistant":
			continue
		start = messages[i - 1]["timestamp"] if i else _time_before(conversation, message["timestamp"])
		if start:
			windows.append((message["message"], get_datetime(start), get_datetime(message["timestamp"])))
	instances = frappe.get_all(
		"BPMN Process Instance",
		filters={"context_doctype": "Chat Conversation", "context_docname": conversation},
		pluck="name",
	)
	if not windows or not instances:
		return {}

	runs = frappe.get_all(
		"AI Agent Run",
		filters={
			"instance": ["in", instances],
			"parent_run": ["is", "not set"],
			"creation": ["between", [windows[0][1], windows[-1][2]]],
		},
		fields=["name", "creation"],
		order_by="creation asc",
	)
	if not runs:
		return {}
	steps_by_run = {}
	for step in frappe.get_all(
		"AI Agent Step",
		filters={"run": ["in", [run.name for run in runs]], "role": "tool"},
		fields=["run", "content"],
		order_by="step_index asc",
	):
		if (step.content or "").strip():
			steps_by_run.setdefault(step.run, []).append(step.content)

	notes = {}
	for message_name, start, end in windows:
		turn_runs = [run.name for run in runs if start < run.creation <= end]
		said = [content for run_name in turn_runs for content in steps_by_run.get(run_name, [])]
		if said:
			notes[message_name] = said
	return notes


def _time_before(conversation: str, timestamp) -> str | None:
	"""When the message before *timestamp* was written, for a reply that opens its history page."""
	previous = frappe.get_all(
		"Chat Message",
		filters={"conversation": conversation, "message_type": ["in", ["User", "Bot"]], "creation": ["<", timestamp]},
		fields=["creation"],
		order_by="creation desc",
		limit=1,
	)
	return str(previous[0].creation) if previous else None


def _replayed_events(metadata: dict) -> list:
	"""The custom events a stored turn would emit again, as {name, value}.

	The result the turn produced is kept under ``agent_result`` — the same place
	the live runner reads it back from. Anything else stored there is not a
	reply and is ignored.
	"""
	result = metadata.get("agent_result")
	if not isinstance(result, dict):
		return []

	from processa.ai_agent_conversations.agui.stream import extension_events

	from processa.api.prosally_chat import card_key

	states = metadata.get("card_states") or {}
	seen = {}
	events = []
	for event in extension_events(result):
		name = getattr(event, "name", "")
		if not name:
			continue
		ordinal = seen[name] = seen.get(name, -1) + 1
		events.append(
			{
				"name": name,
				"value": getattr(event, "value", None) or {},
				"state": states.get(card_key(name, ordinal), ""),
			}
		)
	return events


@frappe.whitelist()
def list_conversations(limit: int = 30) -> list:
	"""The current user's chat conversations for the one-ai history sidebar
	(WI-001678), newest first. Owner-scoped by construction.

	Restricted to the page's own agents. A chat belonging to another surface
	— Logix, ProsAlly, Docu, anything registered later — is not browsable
	here: the page cannot resume it, and the legacy Lumina sidebar excluded
	exactly the same conversations (_registry_only_agent_modes in lumina.py,
	written after 154 Docu chats leaked into it).
	"""
	from frappe.utils import cint

	from processa.api.a2a import one_ai_conversation_modes

	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))
	return frappe.get_all(
		"Chat Conversation",
		filters={
			"owner": frappe.session.user,
			"agent_mode": ["in", one_ai_conversation_modes()],
			"is_eval": 0,
		},
		fields=["name", "title", "agent_mode", "last_updated", "status"],
		order_by="last_updated desc",
		limit=min(cint(limit) or 30, 100),
	)
