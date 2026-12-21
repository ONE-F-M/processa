# Copyright (c) 2026, one-fm and contributors
"""Send a chat agent's answer back to the Google Chat thread its conversation came from."""

import json

import frappe
import requests
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import service_account

from processa.processa_engine.dispatch.google_chat import CHAT_SCOPES
from processa.utils.google_chat_stream import CHAT_API, commit_stream

TITLE_PREFIX = "Google Chat "
MAX_TEXT = 3800


def reply_to_google_chat(doc, method=None) -> None:
	"""Chat Message after_insert: queue a chat agent's answer for the Google Chat conversation it is in."""
	if doc.message_type != "Bot" or not doc.text or doc.tool_calls:
		return
	conversation = frappe.db.get_value(
		"Chat Conversation", doc.conversation, ["title", "agent_mode"], as_dict=True
	)
	if not conversation or not (conversation.title or "").startswith(TITLE_PREFIX):
		return
	chat_agent = {"chat_mode_label": conversation.agent_mode, "agent_type": "Chat"}
	if not frappe.db.exists("AI Agent Configuration", chat_agent):
		return
	frappe.enqueue(
		"processa.utils.google_chat_reply.send_reply",
		queue="short",
		enqueue_after_commit=True,
		title=conversation.title,
		text=doc.text,
	)


def send_reply(title: str, text: str) -> None:
	"""Post text to the space and session thread named in a Google Chat conversation title."""
	target = title.removeprefix(TITLE_PREFIX)
	space, _, thread = target.partition("/threads/")
	headers = chat_headers()
	text = text[:MAX_TEXT]
	if commit_stream(space, text, headers):
		return
	body, params = {"text": text}, {}
	if thread:
		body["thread"] = {"name": target}
		params = {"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}
	response = requests.post(
		f"{CHAT_API}/{space}/messages", headers=headers, params=params, json=body, timeout=10
	)
	response.raise_for_status()


def chat_headers() -> dict:
	sa_json = frappe.get_cached_doc("Processa Settings").get_password("google_chat_service_account_json")
	credentials = service_account.Credentials.from_service_account_info(
		json.loads(sa_json), scopes=CHAT_SCOPES
	)
	credentials.refresh(GoogleRequest())
	return {"Authorization": f"Bearer {credentials.token}", "Content-Type": "application/json"}
