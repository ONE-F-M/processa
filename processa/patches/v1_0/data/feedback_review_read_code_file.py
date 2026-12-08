# AI Feedback Review Tool - read_code_file. The text of one file under apps/, from this site's checkout.
# ruff: noqa: F821
from processa.ai_agent_registry.definitions.frontend_agent.tools import read_text

LIMIT = 4000

read = read_text(str(task_data.get("path") or "").strip())
if read["ok"]:
	result["path"] = read["path"]
	result["content"] = read["content"][:LIMIT]
	result["truncated"] = read["truncated"] or len(read["content"]) > LIMIT
else:
	result["error"] = read["error"]
