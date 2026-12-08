# Copyright (c) 2026, kartiksharma9319@gmail.com and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.permissions import AUTOMATIC_ROLES
from frappe.utils import now

from processa.utils.session import as_user

# Export key, DocType. Tools before skills before configurations: each links to the one before it.
AGENT_RECORD_SETS = (
	("agent_tools", "AI Agent Tool"),
	("ai_skills", "AI Skill"),
	("agent_configurations", "AI Agent Configuration"),
)
AGENT_DOCTYPES = {doctype for _key, doctype in AGENT_RECORD_SETS}
# Roles that may carry a script approval across sites in a config import.
IMPORT_APPROVAL_ROLES = ("System Manager", "Business Analyst")


# ============================================
# Configuration Export / Import API
#
# Exports and imports the Server Scripts, Workflow States, Workflow Action Masters,
# agent users, AI Agent Configurations, AI Skills, AI Agent Tools and Approved Script
# Approval Requests a BPMN process model references, to copy them between environments
# (e.g. BA site to Production).
# ============================================


@frappe.whitelist()
def export_bpmn_config(xml_content: str, model_name: str | None = None) -> dict:
	"""Return the Server Scripts, Workflow States, Workflow Action Masters and agent records the BPMN XML
	references, and with model_name the Approved Script Approval Requests of its script tasks, for download."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	if not xml_content or not xml_content.strip():
		frappe.throw(_("BPMN XML content is required"))

	from processa.processa_engine.maps.references import extract_bpmn_references

	refs = extract_bpmn_references(xml_content)
	agent_records = _agent_records(refs["agent_configurations"])
	tool_scripts = {tool["script"] for tool in agent_records["agent_tools"] if tool.get("script")}

	# ── Collect Server Scripts ────────────────────────────────────────────
	server_scripts = []
	for script_name in sorted(refs["server_scripts"] | tool_scripts):
		if not frappe.db.exists("Server Script", script_name):
			continue
		doc = frappe.get_doc("Server Script", script_name)
		server_scripts.append({
			"name": doc.name,
			"script_type": doc.script_type,
			"reference_doctype": doc.reference_doctype or "",
			"doctype_event": doc.doctype_event or "",
			"script": doc.script or "",
			"api_method": doc.api_method or "",
			"allow_guest": doc.allow_guest or 0,
			"event_frequency": doc.event_frequency or "",
			"cron_format": doc.cron_format or "",
			"module": doc.module or "",
			"disabled": doc.disabled or 0,
		})

	# ── Collect Workflow States ───────────────────────────────────────────
	workflow_states = []
	for state_name in sorted(refs["workflow_states"]):
		if not frappe.db.exists("Workflow State", state_name):
			continue
		doc = frappe.get_doc("Workflow State", state_name)
		workflow_states.append({
			"name": doc.name,
			"workflow_state_name": doc.workflow_state_name or doc.name,
			"style": doc.style or "",
			"icon": doc.icon or "",
		})

	# ── Collect Workflow Action Masters ───────────────────────────────────
	workflow_action_masters = []
	for action_label in sorted(refs["workflow_actions"]):
		existing = frappe.db.get_value(
			"Workflow Action Master",
			{"workflow_action_name": action_label},
			["name", "workflow_action_name"],
			as_dict=True,
		)
		if not existing:
			continue
		workflow_action_masters.append({
			"name": existing.name,
			"workflow_action_name": existing.workflow_action_name,
		})

	script_approval_requests = _script_approval_requests(xml_content, model_name)

	export_metadata = {
		"source_site": frappe.local.site,
		"export_date": now(),
		"exported_by": frappe.session.user,
		"version": "1.0",
	}
	if model_name:
		export_metadata["process_implementation"] = (
			frappe.db.get_value("BPMN Process Model", model_name, "process_implementation") or None
		)

	return {
		"export_metadata": export_metadata,
		"server_scripts": server_scripts,
		"workflow_states": workflow_states,
		"workflow_action_masters": workflow_action_masters,
		**agent_records,
		"script_approval_requests": script_approval_requests,
		"counts": {
			"server_scripts": len(server_scripts),
			"workflow_states": len(workflow_states),
			"workflow_action_masters": len(workflow_action_masters),
			**{key: len(records) for key, records in agent_records.items()},
			"script_approval_requests": len(script_approval_requests),
		},
	}


def _script_approval_requests(xml_content: str, model_name: str | None) -> list:
	"""The Approved requests for the script tasks on this map, with the items each one approves."""
	if not model_name:
		return []
	frappe.has_permission("BPMN Process Model", "read", model_name, throw=True)
	process = frappe.db.get_value("BPMN Process Model", model_name, "process_name")
	if not process:
		return []
	from processa.ai_agent_security.code_checks.script_gate import script_task_sources

	tasks = {
		(bpmn_id, script)
		for _label, _code, _allowed, bpmn_id, script in script_task_sources(xml_content)
		if script
	}
	requests = []
	for doc in frappe.get_list(
		"Script Approval Request",
		filters={"process_name": process, "status": "Approved"},
		fields=[
			"name",
			"script_task",
			"script_task_label",
			"server_script",
			"reason",
			"approved_by",
			"approved_on",
		],
		order_by="name asc",
	):
		if (doc.script_task, doc.server_script) not in tasks:
			continue
		items = frappe.get_list(
			"Script Approval Request Item",
			parent_doctype="Script Approval Request",
			filters={"parent": doc.name},
			fields=["category", "item_name", "library", "lines"],
			order_by="idx asc",
		)
		requests.append(
			json.loads(frappe.as_json({**doc, "process_name": process, "requested_items": items}))
		)
	return requests


def _agent_records(agent_names: set) -> dict:
	"""The referenced agent configurations with their child tables, plus the skills and tools they link to."""
	configurations, skills, tools = [], [], []
	skill_names, tool_names, user_names = set(), set(), set()
	for name in sorted(agent_names):
		if not frappe.db.exists("AI Agent Configuration", name):
			continue
		doc = frappe.get_doc("AI Agent Configuration", name)
		configurations.append(_record_payload(doc))
		skill_names.update(row.skill for row in doc.enabled_skills if row.skill)
		if doc.agent_user:
			user_names.add(doc.agent_user)
	for name in sorted(skill_names):
		if not frappe.db.exists("AI Skill", name):
			continue
		doc = frappe.get_doc("AI Skill", name)
		skills.append(_record_payload(doc))
		tool_names.update(row.tool for row in doc.allowed_tools if row.tool)
	for name in sorted(tool_names):
		if frappe.db.exists("AI Agent Tool", name):
			tools.append(_record_payload(frappe.get_doc("AI Agent Tool", name)))
	users = [_agent_user_payload(name) for name in sorted(user_names) if frappe.db.exists("User", name)]
	return {
		"agent_users": users,
		"agent_configurations": configurations,
		"ai_skills": skills,
		"agent_tools": tools,
	}


def _agent_user_payload(email: str) -> dict:
	"""The user an agent runs as and the roles it holds; no password, keys or other personal fields."""
	user = frappe.get_doc("User", email)
	return {
		"name": user.name,
		"first_name": user.first_name,
		"last_name": user.last_name or "",
		"user_type": user.user_type,
		"roles": sorted({row.role for row in user.roles} - set(AUTOMATIC_ROLES)),
	}


def _record_payload(doc) -> dict:
	"""The document's own fields and child rows, without the metadata a site stamps on them."""
	data = doc.as_dict(no_default_fields=True, no_child_table_fields=True, no_private_properties=True)
	data["name"] = doc.name
	return json.loads(frappe.as_json(data))


@frappe.whitelist(methods=["POST"])
def import_bpmn_config(config_json: str, model_name: str | None = None) -> dict:
	"""Import the records of an export_bpmn_config payload; returns created, skipped, needs_confirmation and failed.
	Workflow States, Action Masters and agent users are created if missing; Server Scripts and agent records
	are created if missing, skipped if identical and flagged if modified."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	try:
		config = json.loads(config_json) if isinstance(config_json, str) else config_json
	except (json.JSONDecodeError, ValueError):
		frappe.throw(_("Invalid JSON configuration data"))

	created = []
	skipped = []
	needs_confirmation = []
	failed = []

	# ── Import Workflow States ────────────────────────────────────────────
	for ws_data in config.get("workflow_states", []):
		name = ws_data.get("name", "")
		if not name:
			continue

		if frappe.db.exists("Workflow State", name):
			skipped.append({"name": name, "type": "Workflow State"})
			continue

		doc = frappe.new_doc("Workflow State")
		doc.__newname = name
		doc.workflow_state_name = ws_data.get("workflow_state_name", name)
		doc.style = ws_data.get("style", "")
		if ws_data.get("icon"):
			doc.icon = ws_data["icon"]

		with as_user("Administrator"):
			doc.insert(ignore_permissions=True)

		created.append({"name": name, "type": "Workflow State"})

	# ── Import Workflow Action Masters ────────────────────────────────────
	for wa_data in config.get("workflow_action_masters", []):
		action_name = wa_data.get("workflow_action_name", "")
		if not action_name:
			continue

		if frappe.db.exists("Workflow Action Master", {"workflow_action_name": action_name}):
			skipped.append({"name": action_name, "type": "Workflow Action Master"})
			continue

		doc = frappe.new_doc("Workflow Action Master")
		doc.workflow_action_name = action_name

		with as_user("Administrator"):
			doc.insert(ignore_permissions=True)

		created.append({"name": action_name, "type": "Workflow Action Master"})

	# ── Import Server Scripts ─────────────────────────────────────────────
	for ss_data in config.get("server_scripts", []):
		name = ss_data.get("name", "")
		if not name:
			continue

		if not frappe.db.exists("Server Script", name):
			# Missing → create immediately
			doc = frappe.new_doc("Server Script")
			doc.__newname = name
			doc.script_type = ss_data.get("script_type", "API")
			doc.script = ss_data.get("script", "")
			doc.reference_doctype = ss_data.get("reference_doctype", "")
			doc.doctype_event = ss_data.get("doctype_event", "")
			doc.api_method = ss_data.get("api_method", "")
			doc.allow_guest = ss_data.get("allow_guest", 0)
			doc.event_frequency = ss_data.get("event_frequency", "")
			doc.cron_format = ss_data.get("cron_format", "")
			doc.module = ss_data.get("module", "")
			doc.disabled = 0

			with as_user("Administrator"):
				doc.insert(ignore_permissions=True)

			created.append({"name": name, "type": "Server Script"})
		else:
			# Exists → compare script content
			existing_doc = frappe.get_doc("Server Script", name)
			incoming_script = ss_data.get("script", "")
			existing_script = existing_doc.script or ""

			if incoming_script.strip() == existing_script.strip():
				skipped.append({"name": name, "type": "Server Script"})
			else:
				needs_confirmation.append({
					"name": name,
					"type": "Server Script",
					"existing_script": existing_script,
					"incoming_script": incoming_script,
				})

	# Agent users first: a configuration links to its user and cannot be saved without it.
	for data in config.get("agent_users", []):
		_import_agent_user(data, created, skipped, failed)

	# Import agent tools, skills and configurations
	for key, doctype in AGENT_RECORD_SETS:
		for data in config.get(key, []):
			_import_agent_record(doctype, data, created, skipped, needs_confirmation, failed)

	# Approvals last: each one names a Server Script imported above, and belongs to the map being imported into.
	source_site = (config.get("export_metadata") or {}).get("source_site") or ""
	target_process = None
	if model_name:
		frappe.has_permission("BPMN Process Model", "read", model_name, throw=True)
		target_process = frappe.db.get_value("BPMN Process Model", model_name, "process_name")
	held_back = {row["name"] for row in needs_confirmation if row["type"] == "Server Script"}
	for data in config.get("script_approval_requests", []):
		_import_script_approval(
			{**data, "process_name": target_process or data.get("process_name")},
			source_site,
			held_back,
			created,
			skipped,
			failed,
		)

	_link_imported_implementation(config, model_name)

	frappe.db.commit()

	return {
		"created": created,
		"skipped": skipped,
		"needs_confirmation": needs_confirmation,
		"failed": failed,
	}


def _link_imported_implementation(config: dict, model_name: str | None):
	"""Give the target model the Process Implementation named in the export when it has none.

	If the model is already deployed, tell the implementation, so it still moves when the config
	is imported after the XML. Never fails the config import.
	"""
	if not model_name or not frappe.db.exists("BPMN Process Model", model_name):
		return
	implementation = ((config.get("export_metadata") or {}).get("process_implementation") or "").strip()
	if not implementation:
		return
	try:
		model = frappe.get_doc("BPMN Process Model", model_name)
		if model.process_implementation or not frappe.db.exists("Process Implementation", implementation):
			return
		model.db_set("process_implementation", implementation, update_modified=False)
		if model.is_active and model.deployed_at:
			from processa.processa_engine.triggers import send_process_model_deployed_message

			send_process_model_deployed_message(model)
	except Exception:
		frappe.log_error(
			title=f"BPMN config import: could not link Process Implementation for {model_name}"[:140],
			message=frappe.get_traceback(),
		)


def _import_script_approval(
	data: dict, source_site: str, held_back: set, created: list, skipped: list, failed: list
):
	"""Recreate an Approved request from another site; only a System Manager or Business Analyst may."""
	from processa.ai_agent_security.code_checks.script_gate import approved_request_names

	label = f"{data.get('server_script')} ({data.get('script_task')})"
	entry = {"name": label, "type": "Script Approval Request"}
	if not set(IMPORT_APPROVAL_ROLES) & set(frappe.get_roles()):
		failed.append(
			{**entry, "reason": _("Only a System Manager or Business Analyst can import script approvals.")}
		)
		return
	missing = [
		doctype
		for doctype, name in (
			("Process", data.get("process_name")),
			("Server Script", data.get("server_script")),
		)
		if not name or not frappe.db.exists(doctype, name)
	]
	if missing:
		failed.append({**entry, "reason": _("{0} not found on this site.").format(", ".join(missing))})
		return
	if data["server_script"] in held_back:
		failed.append(
			{
				**entry,
				"reason": _(
					"Its Server Script differs on this site; confirm the overwrite, then import again."
				),
			}
		)
		return
	items = data.get("requested_items") or []
	wanted = {row.get("item_name") for row in items}
	if wanted <= approved_request_names(data["process_name"], data["script_task"], data["server_script"]):
		skipped.append(entry)
		return
	doc = frappe.get_doc(
		{
			"doctype": "Script Approval Request",
			"process_name": data["process_name"],
			"script_task": data["script_task"],
			"script_task_label": data.get("script_task_label") or "",
			"server_script": data["server_script"],
			"reason": data.get("reason") or "",
			"requested_items": [
				{key: row.get(key) for key in ("category", "item_name", "library", "lines")} for row in items
			],
			"status": "Approved",
			"source": "Imported",
			"requested_by": frappe.session.user,
			"approved_by": frappe.session.user,
			"approved_on": now(),
			"decision_note": _("Approved on {0} by {1} on {2} as {3}.").format(
				source_site or _("another site"),
				data.get("approved_by"),
				data.get("approved_on"),
				data.get("name"),
			),
		}
	)
	# Written without hooks: a new request starts the Script Security Approval review and would reopen it.
	doc.set_new_name()
	doc.set_parent_in_children()
	doc.set_user_and_timestamp()
	doc.db_insert()
	for row in doc.requested_items:
		row.db_insert()
	created.append({"name": doc.name, "type": "Script Approval Request"})


def _import_agent_user(data: dict, created: list, skipped: list, failed: list):
	"""Create an agent's user with its roles when the site lacks it; a user that exists is left exactly as it is."""
	email = data.get("name", "")
	if not email:
		return
	if frappe.db.exists("User", email):
		skipped.append({"name": email, "type": "User"})
		return
	if "System Manager" not in frappe.get_roles():
		failed.append({"name": email, "type": "User", "reason": _("Only a System Manager can create an agent's user.")})
		return
	# Administrator and the roles every user gets by itself are never granted from a file.
	roles = [role for role in data.get("roles") or [] if role not in AUTOMATIC_ROLES]
	missing = [role for role in roles if not frappe.db.exists("Role", role)]
	user = frappe.new_doc("User")
	user.update({
		"email": email,
		"first_name": data.get("first_name") or email,
		"last_name": data.get("last_name") or "",
		"user_type": data.get("user_type") or "System User",
		"enabled": 1,
		"send_welcome_email": 0,
		"allowed_in_mentions": 0,
		"document_follow_notify": 0,
		"thread_notify": 0,
		"roles": [{"role": role} for role in roles if role not in missing],
	})
	user.flags.no_welcome_mail = True
	frappe.db.savepoint("config_import_user")
	try:
		user.insert()
	except frappe.ValidationError as exc:
		frappe.db.rollback(save_point="config_import_user")
		failed.append({"name": email, "type": "User", "reason": str(exc)})
		return
	created.append({"name": email, "type": "User"})
	if missing:
		failed.append({
			"name": email,
			"type": "User roles",
			"reason": _("Created without these roles, which this site does not have: {0}").format(", ".join(missing)),
		})


def _import_agent_record(
	doctype: str, data: dict, created: list, skipped: list, needs_confirmation: list, failed: list
):
	"""Create a missing record, skip an identical one, or queue a changed one for the user's decision."""
	name = data.get("name", "")
	if not name:
		return
	incoming = {k: v for k, v in data.items() if k != "name"}
	if frappe.db.exists(doctype, name):
		existing = _record_payload(frappe.get_doc(doctype, name))
		existing.pop("name", None)
		if existing == incoming:
			skipped.append({"name": name, "type": doctype})
			return
		needs_confirmation.append({
			"name": name,
			"type": doctype,
			"existing_text": json.dumps(existing, indent=2, sort_keys=True),
			"incoming_text": json.dumps(incoming, indent=2, sort_keys=True),
			"incoming_data": data,
		})
		return
	frappe.db.savepoint("config_import_record")
	try:
		_write_agent_record(doctype, name, incoming, is_new=True)
	except (frappe.ValidationError, frappe.LinkValidationError, frappe.MandatoryError) as exc:
		# A record that cannot be saved here (a model or user the site lacks) is reported, not dropped silently.
		frappe.db.rollback(save_point="config_import_record")
		failed.append({"name": name, "type": doctype, "reason": str(exc)})
		return
	created.append({"name": name, "type": doctype})


def _write_agent_record(doctype: str, name: str, fields: dict, is_new: bool):
	"""Insert or overwrite one agent record from its payload; child tables are replaced whole."""
	if is_new:
		doc = frappe.new_doc(doctype)
		doc.__newname = name
	else:
		doc = frappe.get_doc(doctype, name)
	doc.update(fields)
	# in_import skips the agent's provider credential re-check and mutes Notifications and Webhooks for this save.
	previous = frappe.flags.in_import
	frappe.flags.in_import = True
	try:
		with as_user("Administrator"):
			if is_new:
				doc.insert(ignore_permissions=True)  # the import runs as Administrator, like the script import above
			else:
				doc.save(ignore_permissions=True)  # confirm_overwrite_config checked the caller's write access first
	finally:
		frappe.flags.in_import = previous


@frappe.whitelist()
def confirm_overwrite_scripts(overwrites: str) -> dict:
	"""
	Overwrite Server Scripts that the user has explicitly confirmed.

	Args:
		overwrites: JSON string — list of objects with "name" and "script" keys

	Returns:
		dict with updated list
	"""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	if not frappe.has_permission("Server Script", "write") and "System Manager" not in frappe.get_roles():
		frappe.throw(
			_("You need the Script Manager or System Manager role to overwrite Server Scripts."),
			frappe.PermissionError,
		)

	try:
		items = json.loads(overwrites) if isinstance(overwrites, str) else overwrites
	except (json.JSONDecodeError, ValueError):
		frappe.throw(_("Invalid overwrites data"))

	updated = []
	for item in items:
		name = item.get("name", "")
		script = item.get("script", "")
		if not name or not frappe.db.exists("Server Script", name):
			continue

		with as_user("Administrator"):
			doc = frappe.get_doc("Server Script", name)
			doc.script = script
			doc.disabled = 0
			doc.save(ignore_permissions=True)

		updated.append({"name": name, "type": "Server Script"})

	frappe.db.commit()

	return {"updated": updated}


@frappe.whitelist(methods=["POST"])
def confirm_overwrite_config(overwrites: str) -> dict:
	"""Overwrite agent tools, skills or configurations the user confirmed in the import dialog.

	overwrites: JSON list of objects with doctype, name and data (the exported record).
	"""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required"))

	try:
		items = json.loads(overwrites) if isinstance(overwrites, str) else overwrites
	except (json.JSONDecodeError, ValueError):
		frappe.throw(_("Invalid overwrites data"))

	is_manager = "System Manager" in frappe.get_roles()
	updated = []
	for item in items:
		doctype = item.get("doctype", "")
		name = item.get("name", "")
		if doctype not in AGENT_DOCTYPES:
			frappe.throw(_("{0} cannot be overwritten from a config file.").format(doctype or _("This record")))
		if not is_manager and not frappe.has_permission(doctype, "write"):
			frappe.throw(
				_("You need write access to {0} or the System Manager role to overwrite it.").format(doctype),
				frappe.PermissionError,
			)
		if not name or not frappe.db.exists(doctype, name):
			continue
		fields = {k: v for k, v in (item.get("data") or {}).items() if k != "name"}
		_write_agent_record(doctype, name, fields, is_new=False)
		updated.append({"name": name, "type": doctype})

	frappe.db.commit()

	return {"updated": updated}
