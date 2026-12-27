# Copyright (c) 2026, one-fm and contributors
"""Sends a message to the running instances of a document when a file is attached to it."""

import frappe

# A map waits for a file by catching this message.
ATTACHMENT_MESSAGE = "File_Attached_Action"


def send_attachment_message(file, method: str | None = None) -> list:
	"""Deliver ATTACHMENT_MESSAGE to the Active instances of the document a File is attached to.
	Returns the instances that caught it; an instance with no catch step for it is left as it was."""
	attached_doctype, attached_name = file.attached_to_doctype, file.attached_to_name
	if not (attached_doctype and attached_name):
		return []

	payload = {
		"file": file.name,
		"file_name": file.file_name,
		"attached_to_doctype": attached_doctype,
		"attached_to_name": attached_name,
	}
	waiting = frappe.get_all(
		"BPMN Process Instance",
		filters={"context_doctype": attached_doctype, "context_docname": attached_name, "status": "Active"},
		pluck="name",
	)
	delivered = []
	for instance_name in waiting:
		try:
			instance = frappe.get_doc("BPMN Process Instance", instance_name)
			instance.receive_message(message_name=ATTACHMENT_MESSAGE, payload=payload)
			# receive_message does not raise on an uncaught message, so this flag is the only signal.
			if instance.flags.get("bpmn_message_caught"):
				delivered.append(instance_name)
		except frappe.ValidationError:
			# The instance finished or was cancelled between the query and the delivery.
			pass
		except Exception:
			frappe.log_error(
				title=f"BPMN message delivery failed: {ATTACHMENT_MESSAGE} to {instance_name}",
				message=frappe.get_traceback(),
			)
	return delivered
