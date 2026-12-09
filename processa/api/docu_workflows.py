# Copyright (c) 2026, one-fm and contributors
"""Docu reads the workflows on a DocType, and says what it read. Read-only: it never creates or edits one."""

import re

import frappe
from frappe import _
from frappe.utils import cint

STATUS_WORDS = {0: "Draft", 1: "Submitted", 2: "Cancelled"}
# "this", "it" and "the form" mean the open DocType, never a DocType called that.
OPEN_REFERENCE = re.compile(r"\b(this|it|the current|the open|the selected|current)\b", re.IGNORECASE)
NOT_A_NAME = {"form", "forms", "doctype", "doctypes", "document", "record", "one", "that", "form it", "thing"}
# The words between a question's verb and "have a workflow" name the DocType: "does <name> have a workflow".
NAME_BEFORE_HAVE = re.compile(
	r"\b(?:does|do|did|is|has|have)\s+(?:the\s+)?(?:doctype\s+|form\s+)?([A-Za-z][\w ]{1,59}?)\s+"
	r"(?:already\s+)?(?:have|has|got|use|uses|contain|contains)\b",
	re.IGNORECASE,
)
QUOTED_NAME = re.compile(
	r"[\"“']([^\"”']{2,60})[\"”']|(?:called|named)\s+([A-Za-z][\w ]{1,59}?)\s*(?:[?.!,]|$)"
)


def _known_doctype(name: str) -> str:
	"""The DocType's own spelling when it exists, whatever the case the person typed."""
	return frappe.db.exists("DocType", name) or ""


def _doctype_in(text: str) -> str:
	"""The longest known DocType whose name appears in the text, or "". Cheap substring test first, word edges second."""
	lowered = text.lower()
	found = [
		n
		for n in frappe.get_all("DocType", pluck="name")
		if len(n) >= 3
		and not n.lower().startswith("workflow")
		and n.lower() in lowered
		and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text, re.IGNORECASE)
	]
	return max(found, key=len) if found else ""


def doctype_for_workflow_question(open_doctype: str, message: str) -> str:
	"""The DocType the question is about.

	"this", "it" and "the form" mean the open DocType. Otherwise a DocType the message names wins over the open
	one. A name that is not a DocType is returned as written, so the answer says it was not found instead of
	quietly answering about the open one.
	"""
	open_doctype = (open_doctype or "").strip()
	text = message or ""
	if open_doctype and OPEN_REFERENCE.search(text):
		return open_doctype
	named = _doctype_in(text)
	if named:
		return named
	asked = QUOTED_NAME.search(text)
	phrase = (asked.group(1) or asked.group(2) or "") if asked else ""
	if not phrase:
		before = NAME_BEFORE_HAVE.search(text)
		phrase = before.group(1) if before else ""
	phrase = phrase.strip()
	if phrase and phrase.lower() not in NOT_A_NAME:
		return _known_doctype(phrase) or phrase
	return open_doctype


def read_doctype_workflows(doctype: str) -> dict:
	"""Every workflow on a DocType with its states and transitions, for the person asking.

	Throws a permission error without read access to Workflow or to the DocType, and an error naming the
	DocType when it does not exist.
	"""
	doctype = (doctype or "").strip()
	user = frappe.flags.get("requesting_user") or frappe.session.user
	frappe.has_permission("Workflow", "read", user=user, throw=True)
	if not doctype:
		frappe.throw(_("Which DocType do you mean? Open it on the step, or give its name."))
	if not frappe.db.exists("DocType", doctype):
		frappe.throw(_("DocType {0} does not exist on this site.").format(doctype))
	frappe.has_permission(doctype, "read", user=user, throw=True)
	workflows = []
	for wf_name in frappe.get_all(
		"Workflow", filters={"document_type": doctype}, pluck="name", order_by="is_active desc, name asc"
	):
		wf = frappe.get_doc("Workflow", wf_name)
		workflows.append(
			{
				"name": wf.name,
				"active": bool(cint(wf.is_active)),
				"states": [
					{"state": s.state, "doc_status": cint(s.doc_status), "allow_edit": s.allow_edit}
					for s in wf.states
				],
				"transitions": [
					{"state": t.state, "action": t.action, "next_state": t.next_state, "allowed": t.allowed}
					for t in wf.transitions
				],
			}
		)
	return {"doctype": doctype, "workflows": workflows}


def workflow_reply(result: dict) -> str:
	"""The reply for a read_doctype_workflows result, written from the result alone."""
	doctype, workflows = result["doctype"], result["workflows"]
	if not workflows:
		return _(
			"I checked this site, and {0} has no workflow. Docu does not create workflows, but Logix can: "
			"shall I hand this over to Logix to create one for {0}?"
		).format(doctype)
	if len(workflows) == 1:
		lines = [_("{0} has one workflow on this site.").format(doctype)]
	else:
		lines = [
			_("{0} has {1} workflows on this site; the active one is marked.").format(doctype, len(workflows))
		]
	for wf in workflows:
		lines.append("")
		lines.append("**{}** ({})".format(wf["name"], _("active") if wf["active"] else _("not active")))
		lines.append(_("States:"))
		for s in wf["states"]:
			lines.append(
				"- {}: {}; {}".format(
					s["state"],
					_(STATUS_WORDS.get(s["doc_status"], str(s["doc_status"]))),
					_("roles that can edit: {0}").format(s["allow_edit"] or _("none")),
				)
			)
		lines.append(_("Transitions:"))
		for t in wf["transitions"]:
			lines.append(
				"- {} → {} → {}; {}".format(
					t["state"],
					t["action"],
					t["next_state"],
					_("allowed roles: {0}").format(t["allowed"] or _("none")),
				)
			)
	return "\n".join(lines)
