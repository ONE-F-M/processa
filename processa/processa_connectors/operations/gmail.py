# Copyright (c) 2026, one-fm and contributors
"""Gmail connector handlers: send a mail, or save it as a draft, as a named company user."""

import base64
from email.message import EmailMessage

import frappe
from frappe import _
from frappe.utils import cstr
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from processa.processa_connectors.google.common import (
	GMAIL_COMPOSE_SCOPE,
	GoogleConfigError,
	get_service,
)


def send_email(params, ctx):
	"""users.messages.send: send the mail as the sendAs user and return its id and threadId."""
	send_as = _check_params(params)
	raw = _build_raw(params)
	sent = _call_gmail(
		"sendEmail",
		send_as,
		lambda service: service.users().messages().send(userId="me", body={"raw": raw}).execute(),
	)
	return {"id": sent.get("id"), "threadId": sent.get("threadId")}


def save_draft(params, ctx):
	"""users.drafts.create: save the mail as a draft of the sendAs user and return its id and messageId."""
	send_as = _check_params(params)
	raw = _build_raw(params)
	draft = _call_gmail(
		"saveDraft",
		send_as,
		lambda service: service.users()
		.drafts()
		.create(userId="me", body={"message": {"raw": raw}})
		.execute(),
	)
	return {"id": draft.get("id"), "messageId": (draft.get("message") or {}).get("id")}


def _addresses(value):
	"""One address or several separated by commas, as a clean comma-separated string."""
	return ", ".join(a.strip() for a in cstr(value).split(",") if a.strip())


def _check_params(params):
	"""Validate sendAs and to before any Google call and return the sendAs address."""
	send_as = cstr(params.get("sendAs")).strip()
	if not send_as:
		frappe.throw(_("Send as is required: give the company email of the user the mail is sent as."))
	if not frappe.db.get_value("User", {"email": send_as, "enabled": 1}, "name"):
		frappe.throw(_("Send as {0} is not the email of an enabled User.").format(send_as))
	if not _addresses(params.get("to")):
		frappe.throw(_("To is required: give at least one recipient address."))
	return send_as


def _build_raw(params):
	"""The message as urlsafe base64 text; From is left out so Gmail fills it from the acting user."""
	message = EmailMessage()
	message["To"] = _addresses(params.get("to"))
	message["Subject"] = cstr(params.get("subject"))
	for header, key in (("Cc", "cc"), ("Bcc", "bcc")):
		addresses = _addresses(params.get(key))
		if addresses:
			message[header] = addresses
	message.set_content(cstr(params.get("body")), subtype="html")
	return base64.urlsafe_b64encode(message.as_bytes()).decode()


def _call_gmail(operation, send_as, request):
	"""Run request(service) on a Gmail client acting as send_as; Google failures become a ValidationError."""
	try:
		service = get_service(
			"gmail", "v1", scopes=[GMAIL_COMPOSE_SCOPE], connector_id="gmail", subject=send_as
		)
		return request(service)
	except (HttpError, RefreshError, GoogleConfigError) as e:
		try:
			frappe.throw(_("Gmail {0} failed: {1}").format(operation, cstr(e)), exc=frappe.ValidationError)
		except frappe.ValidationError as error:
			raise error from e
