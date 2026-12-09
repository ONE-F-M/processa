"""Technical Research reads files, searches code and fetches pages through HTTP operations; the technical_research connector and the get_readme and get_file handlers are removed."""

import frappe

from processa.processa_connectors.seed import import_manifest, import_operation

GITHUB_RAW = {"Accept": "application/vnd.github.raw+json"}
CONTENTS_URL = (
	"repos/{{ params.owner }}/{{ params.repo }}/contents/{{ (params.path or '') | trim('/') | urlencode }}"
)
_OWNER = {
	"name": "owner",
	"label": "Owner",
	"type": "String",
	"required": True,
	"help": "The organisation, such as ONE-F-M.",
}
_REPO = {
	"name": "repo",
	"label": "Repository",
	"type": "String",
	"required": True,
	"help": "The repository name, such as processa.",
}
_REF = {
	"name": "ref",
	"label": "Ref",
	"type": "String",
	"required": False,
	"help": "A branch, tag or commit. HEAD when empty.",
}
_PATH = {"name": "path", "label": "Path", "type": "String", "required": True}
_TEXT_MAP = {"text": "text"}

GITHUB_OPERATIONS = [
	{
		"value": "get_file_text",
		"label": "Read a file as text",
		"description": "The file's text, as GitHub returns it raw.",
		"executionType": "HTTP Request",
		"http": {
			"method": "GET",
			"url": CONTENTS_URL,
			"query": {"ref": "{{ params.ref }}"},
			"headers": GITHUB_RAW,
			"responseMap": _TEXT_MAP,
		},
		"output": {"text": "The file text"},
		"fields": [_OWNER, _REPO, _PATH, _REF],
	},
	{
		"value": "get_readme_text",
		"label": "Read the README as text",
		"description": "The repository README, as GitHub returns it raw.",
		"executionType": "HTTP Request",
		"http": {
			"method": "GET",
			"url": "repos/{{ params.owner }}/{{ params.repo }}/readme",
			"headers": GITHUB_RAW,
			"responseMap": _TEXT_MAP,
		},
		"output": {"text": "The README text"},
		"fields": [_OWNER, _REPO],
	},
	{
		"value": "search_code",
		"label": "Search a repository's code",
		"description": "Files in the default branch that contain the text: path, repository and the matching fragment.",
		"executionType": "HTTP Request",
		"http": {
			"method": "GET",
			"url": "search/code",
			"query": {"q": "{{ params.text }} repo:{{ params.owner }}/{{ params.repo }}", "per_page": "20"},
			"headers": {"Accept": "application/vnd.github.text-match+json"},
			"responseMap": {"total": "total_count", "items": "items"},
		},
		"output": {"total": "Number of matching files", "items": "Matching files with text_matches"},
		"fields": [
			_OWNER,
			_REPO,
			{
				"name": "text",
				"label": "Text",
				"type": "String",
				"required": True,
				"help": "The text to search for.",
			},
		],
	},
]

FETCH_BODY = (
	'{"model": "claude-haiku-5-5", "max_tokens": 4096, '
	'"system": "Fetch the URL and reply with the page text only.", '
	'"tools": [{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 1}], '
	'"messages": [{"role": "user", "content": {{ ("Fetch " ~ (params.url or "")) | tojson }}}]}'
)

SEARCH_BODY = (
	'{"model": "claude-haiku-5-5", "max_tokens": 1024, '
	'"system": "Search the web for the query. Reply with the best sources only, one line each: title and URL.", '
	'"tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}], '
	'"messages": [{"role": "user", "content": {{ (params.query or "") | tojson }}}]}'
)

CLAUDE_CONNECTOR = {
	"connectorId": "claude_web_search",
	"label": "Claude Web Search",
	"description": "Web search and page fetch through Claude's built-in web tools on the Anthropic Messages API. Enter an Anthropic API key as the connector's Auth Secret.",
	"execution": {
		"type": "HTTP Request",
		"baseUrl": "https://api.anthropic.com",
		"timeout": 60,
		"auth": {"type": "API Key Header", "source": "On this connector", "headerName": "x-api-key"},
	},
	"operations": [],
}

SEARCH = {
	"value": "search",
	"label": "Search the web",
	"description": "One query. Returns Claude's web search results (title, url, page age) and its short answer in content.",
	"executionType": "HTTP Request",
	"http": {
		"method": "POST",
		"url": "/v1/messages",
		"headers": {"anthropic-version": "2023-06-01"},
		"body": SEARCH_BODY,
		"responseMap": {"content": "content"},
	},
	"output": {"content": "Search results and a short answer"},
	"fields": [
		{"name": "query", "label": "Query", "type": "Text", "required": True, "help": "One search query."}
	],
}

FETCH_PAGE = {
	"value": "fetch_page",
	"label": "Read a web page",
	"description": "One public URL. Returns the page text in content.",
	"executionType": "HTTP Request",
	"http": {
		"method": "POST",
		"url": "/v1/messages",
		"headers": {"anthropic-version": "2023-06-01", "anthropic-beta": "web-fetch-2025-09-10"},
		"body": FETCH_BODY,
		"responseMap": {"content": "content"},
	},
	"output": {"content": "The fetched page"},
	"fields": [
		{
			"name": "url",
			"label": "URL",
			"type": "String",
			"required": True,
			"help": "The full URL of the page.",
		}
	],
}


def execute():
	if frappe.db.exists("BPMN Connector", "github"):
		first = frappe.db.count("BPMN Connector Operation", {"connector": "github"}) + 1
		for idx, operation in enumerate(GITHUB_OPERATIONS, start=first):
			import_operation("github", operation, idx)
	import_manifest({**CLAUDE_CONNECTOR, "operations": [SEARCH]})
	if frappe.db.exists("BPMN Connector", "claude_web_search"):
		count = frappe.db.count("BPMN Connector Operation", {"connector": "claude_web_search"})
		import_operation("claude_web_search", FETCH_PAGE, count + 1)
	for operation in ("get_readme", "get_file"):
		remove_operation("github", operation)
	remove_connector("technical_research")


def remove_operation(connector_id, operation_id):
	filters = {"connector": connector_id, "operation_id": operation_id}
	for name in frappe.get_all("BPMN Connector Operation", filters=filters, pluck="name"):
		delete_record("BPMN Connector Operation", name)


def remove_connector(connector_id):
	for name in frappe.get_all("BPMN Connector Operation", filters={"connector": connector_id}, pluck="name"):
		delete_record("BPMN Connector Operation", name)
	if frappe.db.exists("BPMN Connector", connector_id):
		delete_record("BPMN Connector", connector_id)


def delete_record(doctype, name):
	frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)  # patch removes stale records
