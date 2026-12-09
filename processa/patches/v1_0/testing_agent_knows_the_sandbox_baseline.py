"""Tell the Testing Agent what the sandbox site already has, and that it has no real model.

The sandbox site starts with a test Process, a switched-off AI Model and an AI Agent Configuration (agents_sandbox/baseline.py names
them). Without this the agent rebuilds them through seed_docs, which cannot do it reliably, or tries to make a script approval. It also
had no wording for a criterion that needs a real model answer: this tells it to skip such a test with an "environment:" reason, which the
sandbox reports as "Could not test". One step, 5b, goes into the system prompt of both Testing Agent records; a record that already has
it, or does not have the line it goes before (edited by hand), is left alone."""

import frappe

from processa.agents_sandbox import baseline

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	f"\n5b. The sandbox site already has a Process '{baseline.PROCESS}', an AI Model '{baseline.MODEL}' (switched off, no key) and"
	f" an AI Agent Configuration '{baseline.AGENT_NAME}' (agent_id '{baseline.AGENT_ID}'): use them, do not seed them again, and"
	" never create a Script Approval Request. There is no real model in the sandbox: a model call returns one fixed reply. If a"
	" criterion needs a real model answer, start its test with test.skip(true, 'environment: no model in the sandbox')."
)


def patched(prompt):
	"""The prompt with step 5b added before step 6, or None when it is not the text this expects."""
	if not prompt or STEP in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


def execute():
	for name in AGENTS:
		if not frappe.db.exists("AI Agent Configuration", name):
			continue
		doc = frappe.get_doc("AI Agent Configuration", name)
		new = patched(doc.system_prompt)
		if new:
			doc.system_prompt = new
			doc.flags.ignore_validate_update_after_submit = True
			doc.save(ignore_permissions=True)  # patch, no user session
