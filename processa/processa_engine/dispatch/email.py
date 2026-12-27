# Copyright (c) 2026, one-fm and contributors
"""Service Task serviceType="send_email": an email to the people the task names."""

import frappe
from frappe import _

from processa.processa_engine.dispatch.common import cfg_truthy, split_config, template_renderer


def dispatch_email(instance, task, task_cfg: dict, amp_html: str = None) -> None:
	"""Email the union of emailTo, emailToDocFields, emailToTableField rows and emailToRoles members, then each signer apart.

	Subject and body are Jinja over {doc, instance, frappe, task_data, recipient_user}.
	"""
	data = frappe._dict(getattr(task, "data", None) or {})
	render, jinja_ctx = template_renderer(
		instance,
		"BPMN send_email: template render failed",
		doctype=task_cfg.get("emailDoctype"),
		data={"task_data": data, "recipient_user": ""},
	)
	doc = jinja_ctx["doc"]

	recipients = split_config(task_cfg.get("emailTo"))

	if doc:
		for field_name in split_config(task_cfg.get("emailToDocFields")):
			recipients += _emails_from_doc_field(doc.get(field_name))

	table_field = (task_cfg.get("emailToTableField") or "").strip()
	if table_field and doc:
		row_field = (task_cfg.get("emailToTableUserField") or "").strip() or "user"
		for row in doc.get(table_field) or []:
			recipients += _emails_from_doc_field(row.get(row_field))

	for role_name in split_config(task_cfg.get("emailToRoles")):
		user_roles = frappe.get_all(
			"Has Role",
			filters={"role": role_name, "parenttype": "User"},
			fields=["parent"],
		)
		for ur in user_roles:
			user_email = frappe.db.get_value("User", ur.parent, "email")
			if user_email and "@" in user_email:
				recipients.append(user_email)

	recipients = list(dict.fromkeys(recipients))
	signers = _signers(instance, task_cfg)

	if not recipients and not signers:
		frappe.log_error(
			title="BPMN send_email: No recipients resolved",
			message=(
				f"Service Task {task_cfg} on instance {instance.name} produced "
				f"no recipient email addresses. Email will not be sent."
			),
		)
		return

	file = _attachment_file(instance, task_cfg, data)
	if recipients:
		_compose_and_send(instance, task_cfg, doc, render, recipients, file, amp_html)

	personal = cfg_truthy(task_cfg.get("emailPersonal"))
	for user in signers:
		jinja_ctx["recipient_user"] = user
		# One signer's bad address must not stop the others.
		try:
			_compose_and_send(
				instance, task_cfg, doc, render, _signer_addresses(user, personal), file, amp_html
			)
		except Exception:
			frappe.log_error(
				title=f"BPMN send_email: not sent to signer {user}", message=frappe.get_traceback()
			)


def _compose_and_send(instance, task_cfg: dict, doc, render, recipients: list, file, amp_html) -> None:
	from processa.processa_engine.notifications.composer import compose_notice, sends_notice

	if sends_notice(task_cfg):
		subject, body, amp_html = compose_notice(instance, task_cfg, doc, render)
	else:
		subject = render(task_cfg.get("emailSubject", "") or f"Notification from {instance.name}")
		raw_body = task_cfg.get("emailBody", "") or subject
		from processa.processa_engine.assignment import decode_html_attr

		body = render(decode_html_attr(raw_body))

		# No AMP with a file: Gmail would show a restyled copy in place of the written wording.
		if not amp_html and not file:
			try:
				from processa.processa_engine.notifications.composer import compose_and_send_info_email

				amp_html = compose_and_send_info_email(instance, task_cfg, subject, body)
			except Exception:
				frappe.log_error(
					title="BPMN send_email: AMP card failed, sending plain HTML",
					message=frappe.get_traceback(),
				)
				amp_html = None

	attachments = None
	if file:
		# The newline stops a one-line name like report.txt being read as a template path.
		name = render(f"{task_cfg.get('emailFileName') or ''}\n").strip() or file.file_name
		# By reference, so the queued email row does not hold the file's bytes.
		attachments = [{"fid": _file_named(instance, file, name.replace("/", ""))}]

	from processa.processa_engine.notifications.composer import send_email

	send_email(
		recipients=recipients,
		subject=subject,
		html_body=body,
		amp_html=amp_html or "",
		sender_account=task_cfg.get("emailAccount", ""),
		reference_doctype=instance.context_doctype or instance.doctype,
		reference_name=instance.context_docname or instance.name,
		cc=task_cfg.get("emailCc", "") or None,
		bcc=split_config(task_cfg.get("emailBcc")) or None,
		attachments=attachments,
	)


def _signers(instance, task_cfg: dict) -> list:
	"""Users behind emailSigners: "signer" started this run, "all_signers" signed the context document."""
	wanted = split_config(task_cfg.get("emailSigners"))
	users = [instance.initiated_by] if "signer" in wanted else []
	if (
		"all_signers" in wanted
		and instance.context_docname
		and frappe.db.exists("DocType", "DSS Response Log")
	):
		users += frappe.get_all(
			"DSS Response Log",
			filters={
				"reference_doctype": instance.context_doctype,
				"reference_docname": instance.context_docname,
				"status": "Success",
			},
			pluck="requester",
		)
	return list(dict.fromkeys(user for user in users if user))


def _signer_addresses(user: str, personal: bool) -> list:
	employee = (
		frappe.db.get_value("Employee", {"user_id": user}, ["company_email", "personal_email"], as_dict=True)
		or frappe._dict()
	)
	addresses = [employee.company_email or frappe.db.get_value("User", user, "email")]
	if personal:
		addresses.append(employee.personal_email)
	return list(dict.fromkeys(a for a in addresses if a and "@" in a))


def _attachment_file(instance, task_cfg: dict, data: dict):
	"""The File named by the emailFileVariable process variable, when it belongs to this run, its document or its initiator."""
	variable = (task_cfg.get("emailFileVariable") or "").strip()
	if not variable:
		return None
	if not data.get(variable):
		raise frappe.ValidationError(_("No file in the process variable {0}.").format(variable))

	file = frappe.get_doc("File", data[variable])
	# Process variables can be set by whoever completes a task, so other people's files stay out.
	attached = (file.attached_to_doctype, file.attached_to_name)
	linked = attached in (
		(instance.doctype, instance.name),
		(instance.context_doctype, instance.context_docname),
	)
	if file.owner != instance.initiated_by and not (file.attached_to_name and linked):
		raise frappe.PermissionError(_("The file {0} does not belong to this process.").format(file.name))
	return file


def _file_named(instance, file, name: str) -> str:
	"""A File called name over the same stored content: a referenced attachment is sent under its File's name."""
	if name == file.file_name:
		return file.name
	found = frappe.db.exists(
		"File", {"file_url": file.file_url, "file_name": name, "attached_to_name": instance.name}
	)
	if found:
		return found
	copy = frappe.copy_doc(file)
	copy.update(
		{
			"file_name": name,
			"folder": None,
			"attached_to_doctype": instance.doctype,
			"attached_to_name": instance.name,
			"attached_to_field": None,
		}
	)
	copy.flags.copy_from_existing_file = True
	return copy.insert().name


def _emails_from_doc_field(val) -> list:
	"""Email addresses for one recipient field: each comma-separated part is an address or a user id looked up on User."""
	if not val:
		return []

	found = []
	for part in split_config(val):
		if "@" in part:
			found.append(part)
			continue
		email = frappe.db.get_value("User", part, "email")
		if email and "@" in email:
			found.append(email)
	return found
