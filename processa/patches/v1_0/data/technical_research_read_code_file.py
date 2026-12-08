# Technical Research Agent - Tool Read Code File. The text of one file under apps/, from this site's checkout.
# ruff: noqa: F821
from processa.ai_agent_registry.definitions.frontend_agent.tools import read_text

MAX_CHARS = 20000

read = read_text(str(task_data.get("path") or "").strip())
if read["ok"]:
	result["path"] = read["path"]
	result["content"] = read["content"][:MAX_CHARS]
	result["trimmed"] = read["truncated"] or len(read["content"]) > MAX_CHARS
else:
	result["error"] = read["error"]
