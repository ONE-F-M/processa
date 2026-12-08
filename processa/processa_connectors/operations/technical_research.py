# Copyright (c) 2026, one-fm and contributors
"""Technical Research connector handlers: a public web page as text, and read-only search and reads of our own code."""

import re
import time

import frappe
from frappe import _
from frappe.utils.html_utils import unescape_html

from processa.ai_agent_registry.definitions.frontend_agent.tools import list_files, read_text
from processa.processa_connectors.operations.http import fetch_url

PAGE_CHARS = 12000
FILE_CHARS = 20000
ALLOWED_APPS = ("processa", "one_fm", "frappe_agile")
EXTENSIONS = (".py", ".js", ".vue", ".json", ".md")
MAX_MATCHES = 50
MAX_SECONDS = 30
MAX_FILES = 100000
LINE_CHARS = 500
_NON_TEXT = re.compile(r"(?is)<(script|style|noscript|svg)\b.*?</\1\s*>|<!--.*?-->")


def read_page(params, ctx):
	"""A public web page as plain text, behind the connector host check."""
	page = fetch_url(str(params.get("url") or ""))
	if not page["ok"]:
		return {"error": page["error"]}
	body = page["body"]
	if "html" in str(page.get("content_type") or "").lower():
		body = unescape_html(re.sub(r"<[^>]*>", " ", _NON_TEXT.sub(" ", body)))
	text = re.sub(r"\s+", " ", body).strip()
	return {
		"url": page["url"],
		"status": page["status"],
		"text": text[:PAGE_CHARS],
		"trimmed": len(text) > PAGE_CHARS,
	}


def read_code_file(params, ctx):
	"""The text of one file under apps/, from this site's checkout."""
	read = read_text(str(params.get("path") or "").strip())
	if not read["ok"]:
		return {"error": read["error"]}
	return {
		"path": read["path"],
		"content": read["content"][:FILE_CHARS],
		"trimmed": read["truncated"] or len(read["content"]) > FILE_CHARS,
	}


def search_code(params, ctx):
	"""Case-insensitive plain-text matches in one or more of our apps."""
	needle = str(params.get("text") or "").strip().lower()
	apps = [app.strip() for app in str(params.get("apps") or "").split(",") if app.strip()]
	if not needle:
		return {"error": _("No text to search for was given.")}
	if not apps or any(app not in ALLOWED_APPS for app in apps):
		return {"error": _("Apps must be a comma-separated list of: {0}.").format(", ".join(ALLOWED_APPS))}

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
	return {"matches": matches, "stopped_by": stopped_by}
