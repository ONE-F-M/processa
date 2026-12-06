# Technical Research Agent - Tool Search Code. Case-insensitive plain-text matches in one or more of our apps.
# ruff: noqa: F821
import time

from processa.ai_agent_registry.definitions.frontend_agent.tools import list_files, read_text

ALLOWED_APPS = ("processa", "one_fm", "frappe_agile")
EXTENSIONS = (".py", ".js", ".vue", ".json", ".md")
MAX_MATCHES = 50
MAX_SECONDS = 30
MAX_FILES = 100000
LINE_CHARS = 500

needle = str(task_data.get("text") or "").strip().lower()
apps = [app.strip() for app in str(task_data.get("apps") or "").split(",") if app.strip()]
wrong_apps = [app for app in apps if app not in ALLOWED_APPS]
if not needle:
	result["error"] = _("No text to search for was given.")
elif not apps or wrong_apps:
	result["error"] = _("Apps must be a comma-separated list of: {0}.").format(", ".join(ALLOWED_APPS))
else:
	started = time.monotonic()
	matches = []
	stopped_by = ""
	for path in list_files(apps, EXTENSIONS, MAX_FILES):
		if len(matches) >= MAX_MATCHES:
			stopped_by = "matches"
			break
		if time.monotonic() - started >= MAX_SECONDS:
			stopped_by = "time"
			break
		read = read_text(path)
		if not read["ok"]:
			continue
		for number, line in enumerate(read["content"].splitlines(), 1):
			if needle in line.lower() and len(matches) < MAX_MATCHES:
				matches.append({"path": read["path"], "line": number, "text": line.strip()[:LINE_CHARS]})
	if len(matches) >= MAX_MATCHES:
		stopped_by = "matches"
	result["matches"] = matches
	result["stopped_by"] = stopped_by
