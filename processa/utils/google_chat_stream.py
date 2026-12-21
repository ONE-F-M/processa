# Copyright (c) 2026, one-fm and contributors
"""Show a progress line in a Google Chat reply, then fill it with the agent's answer."""

import json

import frappe
import requests
from frappe import _

CHAT_API = "https://chat.googleapis.com/v1"
CHAT_SCOPES = ["https://www.googleapis.com/auth/chat.bot"]
PROGRESS_TEXT = "Working on it..."
STREAM_IDLE_SECONDS = 600


def start_stream(message_name: str, space_name: str) -> bool:
	"""Open a progress reply to a user's message; False means the caller sends a normal reply."""
	try:
		response = requests.post(
			f"{CHAT_API}/{space_name}/streamMessages",
			headers=chat_headers(),
			json={"referencedMessage": message_name, "progressText": PROGRESS_TEXT},
			timeout=10,
		)
		response.raise_for_status()
		stream = response.json()
		frappe.cache.set_value(
			stream_key(space_name),
			{"name": stream["name"], "token": stream["nextChunkToken"]},
			expires_in_sec=STREAM_IDLE_SECONDS,
		)
	except Exception:
		frappe.log_error(title="Google Chat stream start failed", message=frappe.get_traceback())
		return False
	return True


def commit_stream(space_name: str, text: str, headers: dict) -> bool:
	"""Fill the waiting progress reply with the answer; False means nothing was sent to the user."""
	stream = frappe.cache.get_value(stream_key(space_name))
	if not stream:
		return False
	frappe.cache.delete_value(stream_key(space_name))
	try:
		response = requests.post(
			f"{CHAT_API}/{stream['name']}:commit",
			headers=headers,
			json={"chunkToken": stream["token"], "streamContentChunks": [{"text": text}]},
			timeout=10,
		)
		response.raise_for_status()
	except Exception:
		frappe.log_error(title="Google Chat stream commit failed", message=frappe.get_traceback())
		return False
	return True


def chat_headers() -> dict:
	"""Bearer headers for the Chat API from the service account in Processa Settings."""
	from google.auth.transport.requests import Request as GoogleRequest
	from google.oauth2 import service_account

	sa_json = frappe.get_cached_doc("Processa Settings").get_password(
		"google_chat_service_account_json", raise_exception=False
	)
	if not sa_json:
		frappe.throw(_("Processa Settings > Google Chat > Service Account JSON is empty."))
	account = json.loads(sa_json)
	credentials = service_account.Credentials.from_service_account_info(account, scopes=CHAT_SCOPES)
	credentials.refresh(GoogleRequest())
	return {"Authorization": f"Bearer {credentials.token}", "Content-Type": "application/json"}


def stream_key(space_name: str) -> str:
	return f"gchat_stream:{space_name}"
