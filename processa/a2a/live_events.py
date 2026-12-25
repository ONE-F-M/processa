"""Live events of a delegated turn: pushed to the owner of the ProsAlly conversation and kept on the task."""

from __future__ import annotations

import json
import time
from contextlib import contextmanager, nullcontext

import frappe

from processa.processa_engine.agent_runtime import turn_signal

DELEGATED_EVENT = "processa_delegated_event"
MAX_EVENTS = 500
LOG_SAVE_SECONDS = 1
KINDS = {turn_signal.TOOL_START_EVENT: "tool_start", turn_signal.TOOL_END_EVENT: "tool_end"}


def compact_record(event: dict) -> dict | None:
	"""The compact record of a tool, reasoning or progress event; None for any other event."""
	kind = KINDS.get(event.get("type"))
	if kind and event.get("toolCallId"):
		keys = ("toolCallId", "toolCallName", "summary", "elapsedMs")
		return {"kind": kind, **{key: event[key] for key in keys if key in event}}
	name = event.get("name")
	if name == turn_signal.REASONING_EVENT:
		return {"kind": "reasoning", "text": (event.get("value") or {}).get("text") or ""}
	if name == turn_signal.PROGRESS_EVENT:
		return {"kind": "progress", "message": (event.get("value") or {}).get("message") or ""}
	return None


@contextmanager
def delegated_events(task, owner: str, agent: str, step: dict, brief: str, conversation: str = ""):
	"""Forward a delegated turn's events to its owner and save the full log on the task when it ends."""
	log = []
	tags = {"agent": agent, "step": step, "brief": brief, "task": task.name, "conversation": conversation}

	def push(record: dict) -> None:
		if len(log) < MAX_EVENTS:
			log.append(record)
		frappe.publish_realtime(DELEGATED_EVENT, {**tags, "event": record}, user=owner)
		save_log()

	saved_at = [0.0]

	def save_log() -> None:
		"""Keep the saved log within a second of the live one so a reopened chat sees the steps so far."""
		if time.monotonic() - saved_at[0] >= LOG_SAVE_SECONDS:
			task.db_set("event_log", json.dumps(log, default=str), update_modified=False)
			# Background job: commit so a reopened chat reads the steps so far.
			frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit
			saved_at[0] = time.monotonic()

	def sink(event: dict) -> None:
		record = compact_record(event)
		if record is not None:
			push(record)

	previous = frappe.flags.get(turn_signal.DELEGATED_SINK_FLAG)
	frappe.flags[turn_signal.DELEGATED_SINK_FLAG] = sink
	started = time.monotonic()
	push({"kind": "status", "state": "working"})
	try:
		yield
	except Exception as e:
		push({"kind": "status", "state": "failed", "reason": str(e)[:300]})
		raise
	else:
		push({"kind": "status", "state": "done", "elapsedMs": int((time.monotonic() - started) * 1000)})
	finally:
		frappe.flags[turn_signal.DELEGATED_SINK_FLAG] = previous
		task.db_set("event_log", json.dumps(log, default=str), update_modified=False)


def publish_cards(task, agent: str, step: dict, proposals: list) -> None:
	"""Tell the owner of the parent conversation which cards a finished step proposes."""
	payload = frappe.parse_json(task.request_payload or "{}")
	parent = payload.get("parent_conversation")
	owner = frappe.db.get_value("Chat Conversation", parent, "owner") if parent else None
	if not (owner and proposals):
		return
	tags = {"agent": agent, "step": step, "brief": payload.get("instruction") or "", "task": task.name}
	record = {"kind": "cards", "proposals": proposals}
	frappe.publish_realtime(DELEGATED_EVENT, {**tags, "conversation": parent, "event": record}, user=owner)


def scope_for(task, payload: dict, agent: str, brief: str):
	"""The events scope for a turn delegated from a ProsAlly conversation, else a scope that does nothing."""
	parent = payload.get("parent_conversation")
	owner = frappe.db.get_value("Chat Conversation", parent, "owner") if parent else None
	if not owner:
		return nullcontext()
	step = {key: (payload.get("context") or {}).get(key) or "" for key in ("element_id", "element_name")}
	return delegated_events(task, owner, agent, step, brief, parent)
