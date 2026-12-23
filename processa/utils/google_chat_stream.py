# Copyright (c) 2026, one-fm and contributors
"""Show a progress line in a Google Chat reply, then fill it with the agent's answer."""

import frappe
import requests

CHAT_API = "https://chat.googleapis.com/v1"
STREAM_IDLE_SECONDS = 600


def start_stream(message_name: str, space_name: str, progress_text: str, headers: dict) -> bool:
	"""Open a progress reply to a user's message; False means the caller sends a normal message."""
	try:
		response = requests.post(
			f"{CHAT_API}/{space_name}/streamMessages",
			headers=headers,
			json={"referencedMessage": message_name, "progressText": progress_text},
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


def stream_key(space_name: str) -> str:
	return f"gchat_stream:{space_name}"
