"""Tell the Testing Agent to number a criterion's sub-points and to show each UI assertion in the video.

A criterion with several sub-points got one assertion line and one video for all of them, so a developer could not tell where each was
checked. This adds one step, 5b, to the system prompt of both Testing Agent records:

- one assertion line per sub-point, its id leading the text: "AC1: AC1.2 the Save button is disabled (UI)". The prefix stays "ACn:", the
  one Submit Assertions, Write Spec and Compute Verdict already read, so a criterion's lines are approved, recorded and listed in the
  verdict's "checked" as before, each with its sub-point id;
- before each (UI) assertion, h.assertStep(page, 'AC1.2', '<text>') from the sandbox's frappe-helpers.js, which shows the text on the
  page for about 1.5 seconds and records when it happened.

A record is left alone when it already has the step, or when it does not have the line the step goes before (edited by hand)."""

import frappe

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5b. When a criterion has several sub-points, write one assertion line per sub-point, in step 4b as well as in the spec, and"
	" start the text of each with its sub-point id: 'AC1: AC1.1 the row is listed (UI)', 'AC1: AC1.2 the Save button is disabled (UI)'."
	" Keep the 'ACn:' prefix; the sub-point id goes after it. For every (UI) assertion call, right before the expect line,"
	" `await h.assertStep(page, 'AC1.2', '<the line without the criterion prefix and the tag>');`. It shows that text on the page for"
	" about 1.5 seconds so the video shows what is checked, and records when. Do not call it for an assertion made through the API."
)


def patched(prompt):
	"""The prompt with step 5b added before step 6, or None when it already has it or is not the text this expects."""
	if not prompt or "5b. When a criterion has several sub-points" in prompt or prompt.count(BEFORE) != 1:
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
