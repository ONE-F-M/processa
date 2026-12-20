"""Seed the "gmail" Connector with Send Email and Save to Drafts, sent as a named company user."""

import frappe

HANDLERS = "processa.processa_connectors.operations.gmail."

FIELDS = [
	{
		"name": "sendAs",
		"label": "Send as",
		"type": "String",
		"required": True,
		"help": "The company email of the user the mail is sent as.",
	},
	{
		"name": "to",
		"label": "To",
		"type": "String",
		"required": True,
		"help": "One address or several separated by commas.",
	},
	{"name": "subject", "label": "Subject", "type": "String", "required": True},
	{"name": "body", "label": "Body", "type": "Text", "required": True, "help": "HTML."},
	{
		"name": "cc",
		"label": "Cc",
		"type": "String",
		"required": False,
		"help": "One address or several separated by commas.",
	},
	{
		"name": "bcc",
		"label": "Bcc",
		"type": "String",
		"required": False,
		"help": "One address or several separated by commas.",
	},
]

GMAIL_CONNECTOR = {
	"connectorId": "gmail",
	"label": "Gmail",
	"description": "Sends a mail, or saves it as a draft, from a company user's own Gmail mailbox.",
	"icon": {
		"path": "M20 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 14H4V8l8 5 8-5v10zm-8-7L4 6h16l-8 5z",
		"color": "#ea4335",
		"label": "Gmail",
	},
	"execution": {
		"type": "HTTP Request",
		"baseUrl": "https://gmail.googleapis.com/gmail/v1",
		"timeout": 30,
		"auth": {
			"type": "Service Account JSON",
			"source": "On this connector",
			"scopes": "https://www.googleapis.com/auth/gmail.compose",
		},
	},
	"operations": [
		{
			"value": "sendEmail",
			"label": "Send Email",
			"method": "users.messages.send",
			"description": "Sends the mail from the mailbox of the Send as user.",
			"executionType": "Python Handler",
			"handlerPath": HANDLERS + "send_email",
			"fields": FIELDS,
			"output": {"id": "The sent message id", "threadId": "The thread id"},
		},
		{
			"value": "saveDraft",
			"label": "Save to Drafts",
			"method": "users.drafts.create",
			"description": "Leaves the mail as a draft in the mailbox of the Send as user.",
			"executionType": "Python Handler",
			"handlerPath": HANDLERS + "save_draft",
			"fields": FIELDS,
			"output": {"id": "The draft id", "messageId": "The draft's message id"},
		},
	],
}


def execute():
	if not frappe.db.table_exists("BPMN Connector"):
		return

	from processa.processa_connectors.manifest import clear_manifest_cache
	from processa.processa_connectors.seed import import_manifest

	import_manifest(GMAIL_CONNECTOR, overwrite=False)
	clear_manifest_cache()
