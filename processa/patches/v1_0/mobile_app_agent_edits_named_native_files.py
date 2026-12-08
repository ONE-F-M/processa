"""The Mobile App Agent may change android/ and ios/ files a work order names, and opens pull requests against staging.

Both changes are exact-match replacements: a prompt line or a base_branch value someone has edited by hand is left alone."""

import frappe

AGENT = "Mobile App Agent"
OLD_LINE = (
	"- Do not touch android/, ios/ or .github/. Signing and native builds cannot be checked here,"
	" so say what native work is needed and leave it."
)
NEW_LINE = (
	"- Change files under android/ or ios/ only when the work order names that native change, and change only those."
	" Signing and native builds cannot be checked here, so say in the pull request what you could not check."
	" Never touch .github/."
)
OLD_BASE_BRANCH = "version-15"
NEW_BASE_BRANCH = "staging"


def prompt_with_native_rule(prompt: str | None) -> str | None:
	"""The prompt with the native-files line replaced, or None when the old line is not there exactly once."""
	if not prompt or prompt.count(OLD_LINE) != 1:
		return None
	return prompt.replace(OLD_LINE, NEW_LINE)


def execute():
	prompt = prompt_with_native_rule(frappe.db.get_value("AI Agent Configuration", AGENT, "system_prompt"))
	if prompt:
		frappe.db.set_value("AI Agent Configuration", AGENT, "system_prompt", prompt)
	frappe.db.set_value(
		"AI Agent Constant",
		{
			"parenttype": "AI Agent Configuration",
			"parent": AGENT,
			"constant_name": "base_branch",
			"constant_value": OLD_BASE_BRANCH,
		},
		"constant_value",
		NEW_BASE_BRANCH,
	)
