# Copyright (c) 2026, one-fm and contributors
"""Inbound Google Chat call: verify Google's token, find the sender's user, start the intake map as them."""

import frappe
from frappe import _
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

CHAT_ISSUER = "chat@system.gserviceaccount.com"
CHAT_CERTS_URL = "https://www.googleapis.com/service_accounts/v1/metadata/x509/" + CHAT_ISSUER
HANDLER_PATH = "/api/method/processa.api.google_chat_inbound.handle_event"
GATEWAY_USER = "google-chat-gateway@processa.local"
INTAKE_MESSAGE = "GoogleChat_Message_Action"


@frappe.whitelist(methods=["POST"])
def handle_event():
	"""Entry point Google Chat calls; only a call the auth hook verified gets here."""
	if not getattr(frappe.local, "google_chat_verified", False):
		frappe.throw(_("Missing Google Chat token."), frappe.PermissionError)
	frappe.response.update(start_intake(frappe.request.get_json(silent=True) or {}))


def authenticate_chat_call() -> None:
	"""Auth hook: Frappe treats any bearer header as a login, so Google's token is checked here."""
	if frappe.request.path != HANDLER_PATH:
		return
	verify_token(frappe.get_request_header("Authorization"))
	frappe.local.google_chat_verified = True
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-setuser
	frappe.set_user(GATEWAY_USER)


def start_intake(event: dict) -> dict:
	"""Start the intake map as the sender's user; the map applies every other rule."""
	if event.get("type") != "MESSAGE":
		return {}

	message = event.get("message") or {}
	sender = message.get("sender") or {}
	space = event.get("space") or message.get("space") or {}
	user = user_for_email(sender.get("email"))
	if not user:
		return {"text": _("You do not have access to this agent.")}

	payload = {
		"sender": user,
		"text": (message.get("argumentText") or message.get("text") or "").strip(),
		"space": space.get("name") or "",
		"space_type": space.get("type") or space.get("spaceType") or "",
		"sender_type": sender.get("type") or "",
	}
	from processa.processa_engine.instances.starting import trigger_process_by_message

	trigger_process_by_message(INTAKE_MESSAGE, frappe.as_json(payload), "User", user, run_as_user=user)
	return {"text": _("Received.")}


def verify_token(authorization: str | None) -> dict:
	"""Check the bearer token Google signs for this project; any failure is a refusal."""
	audience = frappe.db.get_single_value("Processa Settings", "google_chat_audience")
	if not audience:
		frappe.throw(_("Google Chat is not configured."), frappe.PermissionError)

	scheme, _sep, token = (authorization or "").partition(" ")
	if scheme.lower() != "bearer" or not token:
		frappe.throw(_("Missing Google Chat token."), frappe.PermissionError)

	try:
		claims = id_token.verify_token(
			token, google_requests.Request(), audience=audience, certs_url=CHAT_CERTS_URL
		)
	except ValueError as e:
		raise frappe.PermissionError(_("Invalid Google Chat token.")) from e

	if claims.get("iss") != CHAT_ISSUER:
		frappe.throw(_("Token was not issued by Google Chat."), frappe.PermissionError)
	return claims


def user_for_email(email: str | None) -> str | None:
	"""The enabled system user with this email, or None; no user is ever created from Chat."""
	if not email:
		return None
	return frappe.db.get_value(
		"User",
		{
			"email": email,
			"enabled": 1,
			"user_type": "System User",
			"name": ["not in", ("Administrator", "Guest")],
		},
		"name",
	)
