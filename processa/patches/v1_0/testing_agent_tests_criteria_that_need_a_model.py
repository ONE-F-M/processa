"""The Testing Agent tests a criterion that needs a real model answer, now that the sandbox can switch to a live model.

A criterion labelled needs_model used to end as "Could not test". Now "Measure the PR" lets it go on to the agent with a line telling it
to call model_mode live before the test and stub after, "Compute Verdict" decides it from the spec like a ui or api criterion, and the
prompt no longer tells the agent to skip it. A test that cannot get a live model skips itself with an "environment:" reason, which the
verdict reports as "Could not test" with that reason. A text edited by hand, or already changed, is left alone."""

import frappe

from processa.agents_sandbox.sandbox.triage_edit import allow_label, instruct, replace_once

MEASURE = "Testing Agent: Measure the PR"
VERDICT = "Testing Agent: Compute Verdict"
AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
LABEL = "needs_model"
NOTE = (
	"Write a spec for each as usual. Call model_mode with mode live before the test that needs the model answer and with mode stub "
	"after it. If the live model is refused, start the test with test.skip(true, 'environment: no live model in the sandbox')."
)
OLD_SENTENCE = "If a criterion needs a real model answer, start its test with test.skip(true, 'environment: no model in the sandbox')."
NEW_SENTENCE = (
	"A criterion that needs a real model answer: call model_mode live before its test and stub after it (the model_mode step above); if the live model "
	"is refused, start its test with test.skip(true, 'environment: no live model in the sandbox')."
)


def measure(script):
	"""Measure the PR with needs_model going on to the agent and the line that tells it how, or None."""
	allowed = allow_label(script, LABEL)
	return instruct(allowed, LABEL, NOTE) if allowed else None


def verdict(script):
	return allow_label(script, LABEL)


def prompt(text):
	return replace_once(text, OLD_SENTENCE, NEW_SENTENCE)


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
