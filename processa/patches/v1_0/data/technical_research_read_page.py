# Technical Research Agent - Tool Read Page. A public web page as readable text, behind the connector host check.
# ruff: noqa: F821
import re

from processa.processa_connectors.operations.http import fetch_url

MAX_CHARS = 12000

page = fetch_url(str(task_data.get("url") or ""))
if not page["ok"]:
	result["error"] = page["error"]
else:
	body = page["body"]
	if "html" in str(page.get("content_type") or "").lower():
		body = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1\s*>|<!--.*?-->", " ", body)
		body = frappe.utils.html_utils.unescape_html(re.sub(r"<[^>]*>", " ", body))
	text = re.sub(r"\s+", " ", body).strip()
	result["url"] = page["url"]
	result["status"] = page["status"]
	result["text"] = text[:MAX_CHARS]
	result["trimmed"] = len(text) > MAX_CHARS
