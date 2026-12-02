"""A coding agent whose agent_user another configuration also holds gets a user of its own; every other agent_user is left alone."""

import frappe

from processa.ai_agent_security import identity
from processa.patches.v1_0 import grant_specialists_work_item_read

DOCTYPE = "AI Agent Configuration"


def execute():
	for name in grant_specialists_work_item_read.AGENTS:
		if not frappe.db.exists(DOCTYPE, name):
			continue
		doc = frappe.get_doc(DOCTYPE, name)
		old_user = doc.get("agent_user")
		if not old_user or old_user == identity.agent_email(name):
			continue
		others = frappe.get_all(
			DOCTYPE,
			filters={"agent_user": old_user, "name": ["!=", name]},
			pluck="name",
			order_by="name asc",
		)
		if not others:
			continue

		doc.db_set("agent_user", None, update_modified=False)
		email = identity.ensure_agent_user(doc)
		if not email:
			# Could not provision: put back what was there rather than leave it empty.
			doc.db_set("agent_user", old_user, update_modified=False)
			continue
		doc.db_set("agent_user", email, update_modified=False)

		# Resync the old user's roles to the configuration that still holds it.
		identity.ensure_agent_user(frappe.get_doc(DOCTYPE, others[0]))
