# Copyright (c) 2026, one-fm and contributors
"""Hand one step to Logix or Docu as a background job linked to the ProsAlly conversation."""

import frappe
from frappe import _
from rq.timeouts import JobTimeoutException

from processa.a2a import execute, local
from processa.processa_engine.agent_runtime.job_limits import PROSALLY_AI_QUEUE

STEP_JOB_TIMEOUT = 600
# The job waits for the agent's turn, so it must not sit on the queue that turn runs on.
STEP_JOB_QUEUE = PROSALLY_AI_QUEUE
RUN_STEP_DELEGATION = "processa.a2a.step_jobs.run_step_delegation"


def delegate_step(
	parent_conversation: str,
	agent: str,
	step: dict,
	brief: str,
	files: list | None = None,
	delegating_agent: str | None = None,
):
	"""Create the A2A Task now and queue the run as the ProsAlly conversation's owner; returns the task."""
	owner = frappe.db.get_value("Chat Conversation", parent_conversation, "owner")
	if not owner:
		frappe.throw(_("Conversation {0} does not exist.").format(parent_conversation))
	extra = {"context": step, "parent_conversation": parent_conversation}
	if files:
		extra["files"] = files
	task = local.delegate(delegating_agent, agent, brief, extra_payload=extra, run_now=False)
	task.db_set("parent_conversation", parent_conversation)
	frappe.enqueue(
		RUN_STEP_DELEGATION,
		queue=STEP_JOB_QUEUE,
		timeout=STEP_JOB_TIMEOUT,
		enqueue_after_commit=True,
		task=task.name,
		run_as=owner,
	)
	return task


def run_step_delegation(task: str, run_as: str):
	"""Background job: run the queued delegation as the person, ending the task failed at the time limit."""
	if run_as != frappe.session.user:
		# The job runs as the chat owner, who may differ from the user that queued it.
		frappe.set_user(run_as)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-setuser
	doc = frappe.get_doc("A2A Task", task)
	config = local.resolve_target(doc.agent_configuration)
	instruction = frappe.parse_json(doc.request_payload or "{}").get("instruction") or ""
	try:
		execute.run_for_task(doc, config, instruction)
	except JobTimeoutException:
		reason = _("{0} did not finish in time").format(config.agent_name)
		execute.fail_to_start(doc, config, "failed", reason)
