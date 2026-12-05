# AI Feedback Review Tool - list_code_files. File paths under a folder of apps/, at most 500.
# ruff: noqa: F821
from processa.ai_agent_registry.definitions.frontend_agent.tools import list_files, resolve

MAX_FILES = 500

prefix = str(task_data.get("prefix") or "").strip().strip("/")
refusal = _("No folder prefix was given.") if not prefix else resolve(prefix + "/x.py")[1]
if refusal:
	result["error"] = refusal
else:
	paths = [
		path for path in list_files([prefix.split("/")[0]]) if path == prefix or path.startswith(prefix + "/")
	]
	result["prefix"] = prefix
	result["files"] = paths[:MAX_FILES]
	result["total"] = len(paths)
	result["truncated"] = len(paths) > MAX_FILES
