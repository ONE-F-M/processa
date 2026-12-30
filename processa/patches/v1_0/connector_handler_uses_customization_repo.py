import re

import frappe

SCRIPT_NAME = "Connector Agent: Tool Propose Python Handler"
NEW_IMPORT = "from processa.api.customization_repo import allowed_repo_owners, repo_for_app"
OLD_IMPORT_LINE = re.compile(
	r"^([ \t]*)from processa\.api\.production_review import\b[^\r\n]*(?<!\w)_?repo_for_app\b[^\r\n]*",
	re.MULTILINE,
)


def execute():
	"""Point the propose-handler script at the repo helpers in customization_repo."""
	if not frappe.db.exists("Server Script", SCRIPT_NAME):
		return
	script = frappe.db.get_value("Server Script", SCRIPT_NAME, "script") or ""
	updated = repoint_handler_script(script)
	if updated != script:
		frappe.db.set_value("Server Script", SCRIPT_NAME, "script", updated, update_modified=False)


def repoint_handler_script(script: str) -> str:
	"""The script text importing the repo helpers from customization_repo under their public names."""
	script = OLD_IMPORT_LINE.sub(lambda match: match.group(1) + NEW_IMPORT, script)
	return script.replace("_repo_for_app(", "repo_for_app(").replace(
		"_allowed_repo_owners(", "allowed_repo_owners("
	)
