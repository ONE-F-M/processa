"""Tell the Testing Agent to skip a spec, with an "environment:" reason, when the data it needs is not on the site.

The sandbox reports test.skip(cond, 'environment: <what is missing>') as "Could not test" with that reason, and Compute Verdict
(verdict_marks_environment_skips) calls it an environment problem. Nothing told the agent to write that skip, so a spec with
missing data failed or skipped with no explanation. This adds one step, 5a, to the system prompt of both Testing Agent records.
A record is left alone when it already has the step, or when it does not have the line the step goes before (edited by hand)."""

import frappe

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5a. If the data a criterion needs is still not on the site after seeding, do not let its spec fail on that and do not"
	" guess: start the test with test.skip(!row, 'environment: <what is missing>'), where row is what you looked up. Use that"
	" exact 'environment:' prefix, and only for data that is missing, never for an assertion that failed."
)


def patched(prompt):
	"""The prompt with step 5a added before step 6, or None when it is not the text this expects."""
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
