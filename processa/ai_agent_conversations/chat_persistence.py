"""
Chat persistence helpers for agent chats.

Stores conversation history in processa's Chat Conversation / Chat Message DocTypes.
Each conversation stores the ``agent_mode`` string it was created with.
A conversation's structured state lives in Chat Session State (see session_state.py).
"""

import json
import re

import frappe
from frappe.desk.doctype.tag.tag import DocTags


# ── Conversation management ────────────────────────────────────────────────────

def create_conversation(agent_mode: str, title: str, user: str, commit: bool = True) -> str:
	"""Create a new Chat Conversation with the given ``agent_mode`` string and return its name.
	create_agent_conversation passes the agent's chat_mode_label, or its agent_id when there is none."""
	title = frappe.utils.strip_html_tags(title).strip() or frappe._("New chat")
	doc = frappe.get_doc({
		"doctype": "Chat Conversation",
		"title": title[:140],
		"agent_mode": agent_mode,
		"status": "Open",
		"participants": [{"user": user}],
		"last_updated": frappe.utils.now_datetime(),
	})
	doc.insert(ignore_permissions=True)
	if commit:
		frappe.db.commit()
	return doc.name


def create_agent_conversation(agent_id: str, title: str = None, user: str = None, commit: bool = True) -> str:
	"""Create a Chat Conversation for an agent purely from its configuration.

	Reads the chat mode label off the agent's AI Agent Configuration and
	stamps it on the conversation, so callers never hardcode a mode string.
	Newly-created agents use this directly; the existing per-agent endpoints
	(ProsAlly / Logix / Docu / Lumina) are repointed to it in their own
	migration stories.
	"""
	from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import get_agent_config

	config = get_agent_config(agent_id)
	if not config:
		frappe.throw(frappe._("No enabled AI Agent Configuration for agent '{0}'.").format(agent_id))

	return create_conversation(
		agent_mode=config.get("chat_mode_label") or agent_id,
		title=title or frappe._("New chat"),
		user=user or frappe.session.user,
		commit=commit,
	)


def close_conversation(conversation_name: str) -> None:
	"""End a chat conversation by handing control to its process map.

	This delivers ``ChatConversation_Close_Action`` to the BPMN Process Instance
	driving the conversation; the diagram's close branch (Cleanup → Conversation
	Ended) is what actually marks the conversation Closed and finalises it.

	Orphaned conversations — no live instance, e.g. inserted while no map with
	the matching start trigger was active, or the instance later Errored — are
	closed directly instead: with no map to run the close branch they would
	otherwise stay Open forever, and a panel that resumes the newest Open
	conversation re-enters them every time (observed live 2026-08-09, after a
	map retirement window left ProsAlly conversations instance-less).
	"""
	if not frappe.db.exists("Chat Conversation", conversation_name):
		return

	inst_name = frappe.db.get_value(
		"BPMN Process Instance",
		{
			"context_doctype": "Chat Conversation",
			"context_docname": conversation_name,
			"status": "Active",
		},
		"name",
	)
	from processa.ai_agent_skills.skill_tools import clear_conversation_skills

	if not inst_name:
		# No orchestration is running — close the conversation record itself so
		# it can't be resumed into the same dead end.
		frappe.db.set_value("Chat Conversation", conversation_name, "status", "Closed")
		clear_conversation_skills(conversation_name)
		return

	try:
		instance = frappe.get_doc("BPMN Process Instance", inst_name)
		instance.receive_message("ChatConversation_Close_Action", payload={})
		clear_conversation_skills(conversation_name)
	except frappe.ValidationError:
		pass  # instance not waiting for the close message — nothing to do
	except Exception:
		frappe.log_error(title="BPMN close delivery failed", message=frappe.get_traceback())


# ── Message persistence ────────────────────────────────────────────────────────

def _agent_name(conversation_name: str) -> str:
	"""Return the agent display name for a conversation (e.g. 'Logix', 'ProsAlly')."""
	agent_mode = frappe.db.get_value("Chat Conversation", conversation_name, "agent_mode")
	return agent_mode or "Logix"


def save_user_message(conversation_name: str, text: str) -> str:
	"""Persist a user message and update conversation metadata."""
	return _save_message(
		conversation_name=conversation_name,
		message_type="User",
		text=text,
		sender=frappe.session.user,
		receiver=_agent_name(conversation_name),
	)


def save_bot_message(conversation_name: str, text: str, metadata: dict | None = None) -> str:
	"""Persist an agent (bot) message and update conversation metadata."""
	return _save_message(
		conversation_name=conversation_name,
		message_type="Bot",
		text=text,
		sender=_agent_name(conversation_name),
		receiver="User",
		metadata=metadata,
	)


def _save_message(
	conversation_name: str,
	message_type: str,
	text: str,
	sender: str,
	receiver: str,
	metadata: dict | None = None,
) -> str:
	"""Insert a Chat Message document and update the parent conversation."""
	if not conversation_name or not frappe.db.exists("Chat Conversation", conversation_name):
		frappe.throw("Invalid conversation")

	if frappe.db.get_value("Chat Conversation", conversation_name, "owner") != frappe.session.user:
		frappe.throw("Not permitted", frappe.PermissionError)

	msg_doc = frappe.get_doc({
		"doctype": "Chat Message",
		"conversation": conversation_name,
		"sender": sender,
		"receiver": receiver,
		"message_type": message_type,
		"text": text,
		"metadata": json.dumps(metadata, default=str) if metadata else None,
	})
	msg_doc.insert(ignore_permissions=True)

	# Update conversation metadata (last_message pointer + timestamp)
	frappe.db.set_value("Chat Conversation", conversation_name, {
		"last_message": msg_doc.name,
		"last_updated": frappe.utils.now_datetime(),
	})
	frappe.db.commit()

	return msg_doc.name


# Repeated replies

REPEAT_TAG = "repeat_reply"
REPEAT_ASK = re.compile(
	r"\b(?:say|tell me|repeat|show me)\s+(?:that|it|this)\b"
	r"|\brepeat (?:yourself|your (?:last |previous )?(?:answer|reply|message))\b"
	r"|\b(?:again|once more|one more time)\s*[?.!]*$"
	r"|\bcome again\b",
	re.IGNORECASE,
)
REPEAT_ONLY = re.compile(
	r"(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
	r"(?:(?:say|tell\s+me)\s+(?:that|it|this)\s+(?:again|once\s+more|one\s+more\s+time)"
	r"|repeat\s+(?:that|it|this|yourself|your\s+(?:last\s+|previous\s+)?(?:answer|reply|message))"
	r"(?:\s+(?:again|once\s+more|one\s+more\s+time))?"
	r"|say\s+again|come\s+again)"
	r"(?:\s+please)?\s*[?.!]*",
	re.IGNORECASE,
)
REPLY_WORDS = ("intent", "response", "options", "action_intent")
ASK_PREVIEW_CHARS = 120


def guard_repeated_reply(doc, method=None):
	"""before_insert on a Bot Chat Message: a reply the same as the last one says what is missing instead.
	The run that produced it is tagged repeat_reply. A user who asked only for a repeat gets the last reply
	again, unless the new reply made something. An error reply is left as it is."""
	if doc.message_type != "Bot" or not doc.conversation:
		return
	rows = frappe.get_all(
		"Chat Message",
		filters={"conversation": doc.conversation, "message_type": ["in", ["User", "Bot"]]},
		fields=["message_type", "text", "metadata", "creation"],
		order_by="creation desc",
		limit_page_length=2,
	)
	if len(rows) < 2 or rows[0].message_type != "User" or rows[1].message_type != "Bot":
		return
	asked, previous = rows
	meta = dict(_parsed_metadata(doc.metadata))
	if meta.get("intent") == "ERROR":
		return
	previous_meta = _parsed_metadata(previous.metadata)
	result = meta["agent_result"] if isinstance(meta.get("agent_result"), dict) else {}
	made = [key for key, value in result.items() if value and key not in REPLY_WORDS]
	only_repeat = REPEAT_ONLY.fullmatch((asked.text or "").strip())
	if only_repeat and not made and previous_meta.get("intent") != "ERROR":
		doc.text = previous.text
		doc.metadata = json.dumps(previous_meta, default=str) if previous_meta else None
		return
	if REPEAT_ASK.search((asked.text or "").strip()):
		return
	repeated = previous_meta.get(REPEAT_TAG) or {}
	if _reply_key(doc.text, meta) != _reply_key(repeated.get("text") or previous.text, previous_meta):
		return
	_replace_repeat(doc, meta, asked.text, again=bool(repeated))
	_tag_turn_run(doc.conversation, asked.creation)


def _replace_repeat(doc, meta: dict, asked_text: str, again: bool) -> None:
	"""Swap the reply text for what is missing, keeping the original text in the metadata."""
	ask = " ".join((asked_text or "").split())
	ask = ask if len(ask) <= ASK_PREVIEW_CHARS else ask[:ASK_PREVIEW_CHARS].rsplit(" ", 1)[0] + "..."
	if again:
		text = frappe._(
			'I still cannot do "{0}" with what I have. Give me the detail I am missing, for example the '
			"step, field or record it is about, or ask for something different."
		).format(ask)
	else:
		text = frappe._(
			'I cannot do "{0}" with what I have, so my answer would be the same as my last one. Tell me '
			"what is missing, for example the step, field or record it is about, or ask for something different."
		).format(ask)
	meta[REPEAT_TAG] = {"text": doc.text}
	if isinstance(meta.get("agent_result"), dict) and "response" in meta["agent_result"]:
		meta["agent_result"]["response"] = text
	doc.text = text
	doc.metadata = json.dumps(meta, default=str)


def _reply_key(text: str, meta: dict) -> tuple:
	"""What makes two replies the same: their words, and everything they carry besides the words."""
	payload = dict(meta["agent_result"]) if isinstance(meta.get("agent_result"), dict) else {}
	payload.pop("response", None)
	return " ".join((text or "").split()).lower(), json.dumps(payload, sort_keys=True, default=str)


def _tag_turn_run(conversation: str, turn_started) -> None:
	"""Tag repeat_reply on the run of the conversation's live instance that answered this turn."""
	instance = frappe.db.get_value(
		"BPMN Process Instance",
		{"context_doctype": "Chat Conversation", "context_docname": conversation, "status": "Active"},
		"name",
	)
	if not instance:
		return
	run = frappe.db.get_value(
		"AI Agent Run",
		{"instance": instance, "creation": [">=", turn_started]},
		"name",
		order_by="creation desc",
	)
	if run:
		DocTags("AI Agent Run").add(run, REPEAT_TAG)


# ── History loading ────────────────────────────────────────────────────────────

def load_history(
	conversation_name: str, limit: int = 30, before: str = None, chain: list | None = None
) -> list[dict]:
	"""
	Return the last *limit* User/Bot messages as a list of
	{"role": "user"|"assistant", "content": "...", "message": "<row name>",
	"timestamp": "...", "metadata": {...}} dicts, oldest first.

	``before`` is a Chat Message name: only messages older than it are returned,
	which is how a reopened conversation pages back past the limit instead of
	being stuck with whatever fitted in the first read.

	``metadata`` is what the turn stored beside its text — the structured result
	that became cards and option buttons while the reply was streaming. Returned
	so a reopened conversation can show those again rather than the words alone.

	``message`` is the Chat Message name. A resumed conversation
	otherwise redraws its replies with no identity, so a rating the user left
	before reloading could not be shown back to them — and they would rate the
	same reply twice, seeing an empty control each time.

	``timestamp`` is the row's ``creation`` datetime as a string (site timezone).

	Reads from the Chat Message table (same DocType Lumina uses).
	"""
	if not conversation_name or not frappe.db.exists("Chat Conversation", conversation_name):
		return []

	if frappe.db.get_value("Chat Conversation", conversation_name, "owner") != frappe.session.user:
		return []

	filters = {
		"conversation": ["in", chain] if chain else conversation_name,
		"message_type": ["in", ["User", "Bot"]],
	}
	if before:
		# Paged by creation, not by name: names are hashes and carry no order. A
		# cursor that has gone reads as no cursor rather than an error — the
		# caller gets the newest page again instead of a failure.
		cutoff = frappe.db.get_value("Chat Message", before, "creation")
		if cutoff:
			filters["creation"] = ["<", cutoff]

	messages = frappe.db.get_all(
		"Chat Message",
		fields=["name", "message_type", "text", "creation", "metadata"],
		filters=filters,
		order_by="creation desc",
		limit=limit,
	)

	# Reverse so oldest is first (chronological order)
	messages.reverse()

	return [
		{
			"role": "user" if m["message_type"] == "User" else "assistant",
			"content": m["text"] or "",
			"message": m["name"],
			"timestamp": str(m["creation"]) if m["creation"] else None,
			"metadata": _parsed_metadata(m.get("metadata")),
		}
		for m in messages
	]


def _parsed_metadata(raw) -> dict:
	"""Stored metadata as a dict. Unreadable metadata is no metadata: a turn
	that saved something malformed must still show its text."""
	if not raw:
		return {}
	if isinstance(raw, dict):
		return raw
	try:
		parsed = json.loads(raw)
	except Exception:
		return {}
	return parsed if isinstance(parsed, dict) else {}
