# Copyright (c) 2026, one-fm and contributors
"""Inbound Google Chat events: verify the token, map the sender to a user, then apply the agent role gate."""

import frappe
import requests
from frappe import _
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

CHAT_ISSUER = "chat@system.gserviceaccount.com"
CHAT_CERTS_URL = "https://www.googleapis.com/service_accounts/v1/metadata/x509/" + CHAT_ISSUER
DIRECT_MESSAGE_TYPES = ("DM", "DIRECT_MESSAGE")
HANDLER_PATH = "/api/method/processa.api.google_chat_inbound.handle_event"
GATEWAY_USER = "google-chat-gateway@processa.local"
AGENT_MESSAGE = "ChatConversation_Message_Action"
TITLE_PREFIX = "Google Chat "
CHAT_SCOPES = ["https://www.googleapis.com/auth/chat.bot"]
LOGGER = frappe.logger("google_chat", allow_site=True)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def handle_event():
	"""Entry point Google Chat calls; the signed token is the only credential."""
	if not getattr(frappe.local, "google_chat_verified", False):
		verify_token(frappe.get_request_header("Authorization"))
	frappe.response.update(process_event(frappe.request.get_json(silent=True) or {}))


def authenticate_chat_call() -> None:
	"""Auth hook: Frappe treats any bearer header as a login, so Google's token is checked here."""
	if frappe.request.path != HANDLER_PATH:
		return
	verify_token(frappe.get_request_header("Authorization"))
	frappe.local.google_chat_verified = True
	frappe.set_user(GATEWAY_USER)


def process_event(event: dict) -> dict:
	"""Answer a direct message from a known user allowed to use the agent."""
	if event.get("type") != "MESSAGE":
		return {}

	message = event.get("message") or {}
	sender = message.get("sender") or {}
	space = event.get("space") or message.get("space") or {}
	if space.get("type") not in DIRECT_MESSAGE_TYPES and space.get("spaceType") not in DIRECT_MESSAGE_TYPES:
		return _refuse(sender.get("email"), "not a direct message")
	if sender.get("type") != "HUMAN":
		return _refuse(sender.get("email"), "sender is not a person")

	user = user_for_email(sender.get("email"))
	if not user:
		return _refuse(sender.get("email"), "no enabled user")

	agent = frappe.conf.get("google_chat_agent")
	if not agent or not user_may_use(agent, user):
		return _refuse(user, "agent role gate")

	text = (message.get("argumentText") or message.get("text") or "").strip()
	if not text:
		return {}

	open_conversation(agent, user, space.get("name") or "", text)
	LOGGER.info(f"allowed user={user} agent={agent}")
	return {"text": _("Received. The agent will reply here.")}


def verify_token(authorization: str | None) -> dict:
	"""Check the bearer token Google signs for this project; any failure is a refusal."""
	audience = frappe.conf.get("google_chat_audience")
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


def user_may_use(agent: str, user: str) -> bool:
	"""The same role gate a browser chat passes."""
	from processa.api.a2a import user_may_use_agent

	config = frappe.db.get_value(
		"AI Agent Configuration", agent, ["enabled", "lifecycle_status"], as_dict=True
	)
	if not config or not config.enabled:
		return False
	if config.lifecycle_status == "Live":
		return user_may_use_agent(agent, user)
	return "System Manager" in frappe.get_roles(user)


def open_conversation(agent: str, user: str, space: str, text: str) -> None:
	"""Write the user's message on their Google Chat conversation, which wakes the agent."""
	title = f"{TITLE_PREFIX}{space}"[:140]
	frappe.set_user(user)
	conversation = frappe.db.get_value(
		"Chat Conversation", {"agent_mode": agent, "title": title, "owner": user, "status": "Open"}, "name"
	)
	if not conversation:
		new = frappe.new_doc("Chat Conversation")
		new.agent_mode = agent
		new.title = title
		new.status = "Open"
		new.append("participants", {"user": user})
		new.insert()
		conversation = new.name

	message = frappe.new_doc("Chat Message")
	message.conversation = conversation
	message.sender = user
	message.receiver = agent
	message.text = text
	message.message_type = "User"
	message.metadata = frappe.as_json({"source": "Google Chat", "space": space})
	message.insert()
	deliver_to_agent(conversation, user, text, message.name)


def deliver_to_agent(conversation: str, user: str, text: str, message_name: str) -> None:
	"""Hand the message to the conversation's running agent process, as the intake map's send step does."""
	from processa.processa_engine.triggers import start_queued_instance

	running = frappe.get_all(
		"BPMN Process Instance",
		filters={
			"context_doctype": "Chat Conversation",
			"context_docname": conversation,
			"status": ["in", ["Queued", "Active"]],
		},
		fields=["name", "status"],
		order_by="status asc",
		limit=1,
	)
	if not running:
		frappe.throw(_("The agent is not running for this conversation."))
	if running[0].status == "Queued":
		start_queued_instance(running[0].name)
	payload = {"user_text": text, "sender": user, "message_name": message_name}
	frappe.get_doc("BPMN Process Instance", running[0].name).receive_message(
		AGENT_MESSAGE, payload=payload, buffer=True
	)


def send_reply_to_chat(doc, method=None) -> None:
	"""Chat Message hook: queue a post to the space when the agent answers a Google Chat conversation."""
	if doc.message_type != "Bot":
		return
	title = frappe.db.get_value("Chat Conversation", doc.conversation, "title") or ""
	if not title.startswith(TITLE_PREFIX):
		return
	frappe.enqueue(
		"processa.api.google_chat_inbound.post_to_space",
		space=title.removeprefix(TITLE_PREFIX),
		text=doc.text,
		enqueue_after_commit=True,
	)


def post_to_space(space: str, text: str) -> None:
	"""Post text to a Google Chat space as the Chat app."""
	from google.oauth2 import service_account

	sa_json = frappe.get_cached_doc("Processa Settings").get_password(
		"google_chat_service_account_json", raise_exception=False
	)
	if not sa_json:
		frappe.throw(_("Processa Settings has no Google Chat service account."))

	credentials = service_account.Credentials.from_service_account_info(
		frappe.parse_json(sa_json), scopes=CHAT_SCOPES
	)
	credentials.refresh(google_requests.Request())
	response = requests.post(
		f"https://chat.googleapis.com/v1/{space}/messages",
		headers={"Authorization": f"Bearer {credentials.token}"},
		json={"text": text},
		timeout=10,
	)
	response.raise_for_status()


def _refuse(who: str | None, reason: str) -> dict:
	LOGGER.warning(f"refused who={who} reason={reason}")
	return {"text": _("You do not have access to this agent.")}
