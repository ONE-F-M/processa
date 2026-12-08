# AI Feedback Review Tool - search_code. Lines under a folder of apps/ that contain a text, at most 50.
# ruff: noqa: F821
from processa.ai_agent_registry.definitions.frontend_agent.tools import list_files, read_text, resolve

LIMIT = 4000
MAX_MATCHES = 50

text = str(task_data.get("text") or "")
prefix = str(task_data.get("prefix") or "").strip().strip("/")
refusal = _("No folder prefix was given.") if not prefix else resolve(prefix + "/x.py")[1]
if not text.strip():
	result["error"] = _("No text to search for was given.")
elif refusal:
	result["error"] = refusal
else:
	matches = []
	for path in list_files([prefix.split("/")[0]]):
		if len(matches) >= MAX_MATCHES:
			break
		if not path.startswith(prefix + "/"):
			continue
		read = read_text(path)
		if not read["ok"]:
			continue
		for number, line in enumerate(read["content"].splitlines(), 1):
			if text in line:
				matches.append({"path": read["path"], "line": number, "text": line.strip()[:LIMIT]})
				if len(matches) >= MAX_MATCHES:
					break
	result["matches"] = matches
	result["truncated"] = len(matches) >= MAX_MATCHES
