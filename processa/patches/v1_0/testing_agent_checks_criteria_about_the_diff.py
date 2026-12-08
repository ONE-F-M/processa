"""The Testing Agent checks a criterion about the code in the diff (a docstring, a rename, a line in patches.txt) against the diff.

A criterion labelled diff_only used to end as "Could not test", since no running page shows it. Now "Measure the PR" lets it go on to the
agent with a line telling it to write a spec that reads the pull request's own diff with h.diff() (the sandbox gives the spec the two
commits) and asserts on it, "Compute Verdict" decides it from that spec like any other criterion, and the prompt gets a step for it.
A text edited by hand, or already changed, is left alone."""

import frappe

from processa.agents_sandbox.sandbox.triage_edit import allow_label, instruct

MEASURE = "Testing Agent: Measure the PR"
VERDICT = "Testing Agent: Compute Verdict"
AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
LABEL = "diff_only"
NOTE = (
	"Write a spec for each that opens no page and logs in as nobody: read the pull request's own diff with h.diff() (or h.diff('path'))"
	" from frappe-helpers, which returns files, added and removed lines, and assert on those lines. Seed no data."
)
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5h. A criterion about the code itself (a docstring, a rename, a line registered in patches.txt) is tested against the diff: its"
	" spec needs no page and no login. Call h.diff() or h.diff('path/to/file') from frappe-helpers: it returns { files, added, removed },"
	" the changed file names and the added and removed lines without the + or -. Assert on them, for example that a docstring line is"
	" among the added lines. An assertion line is still required, as for any spec."
)
OLD_CAN_NOT = "(a unit test, a diff-only check, something only production has)"
NEW_CAN_NOT = "(a unit test, something only production has)"


def measure(script):
	"""Measure the PR with diff_only going on to the agent and the line that tells it how, or None."""
	allowed = allow_label(script, LABEL)
	return instruct(allowed, LABEL, NOTE) if allowed else None


def verdict(script):
	return allow_label(script, LABEL)


def prompt(text):
	"""The prompt with step 5h added before step 6 and the diff-only check no longer listed as untestable, or None."""
	if not text or STEP in text or text.count(BEFORE) != 1:
		return None
	text = text.replace(BEFORE, STEP + BEFORE)
	return text.replace(OLD_CAN_NOT, NEW_CAN_NOT) if text.count(OLD_CAN_NOT) == 1 else text


def execute():
	for doctype, name, field, change in (
		("Server Script", MEASURE, "script", measure),
		("Server Script", VERDICT, "script", verdict),
		*(("AI Agent Configuration", agent, "system_prompt", prompt) for agent in AGENTS),
	):
		if frappe.db.exists(doctype, name):
			new = change(frappe.db.get_value(doctype, name, field))
			if new:
				frappe.db.set_value(doctype, name, field, new)
