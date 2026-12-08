"""Seed the "technical_research" connector: read a web page, search our code and read one of our code files, for the Technical Research Agent."""

HANDLER = "processa.processa_connectors.operations.technical_research"

TECHNICAL_RESEARCH_CONNECTOR = {
	"connectorId": "technical_research",
	"label": "Technical Research",
	"description": "Reads a public web page as text, and searches and reads our own code. Read-only.",
	"execution": {"type": "Python Handler", "auth": {"type": "None"}},
	"operations": [
		{
			"value": "read_page",
			"label": "Read a web page",
			"description": "A public web page as plain text. Internal addresses are refused.",
			"executionType": "Python Handler",
			"handlerPath": f"{HANDLER}.read_page",
			"output": {
				"url": "The page URL",
				"status": "HTTP status",
				"text": "The page text",
				"trimmed": "True when the text was cut",
			},
			"fields": [
				{
					"name": "url",
					"label": "URL",
					"type": "String",
					"required": True,
					"help": "The full URL of the page.",
				}
			],
		},
		{
			"value": "search_code",
			"label": "Search our code",
			"description": "Case-insensitive plain-text matches in processa, one_fm or frappe_agile: file path, line number and line.",
			"executionType": "Python Handler",
			"handlerPath": f"{HANDLER}.search_code",
			"output": {
				"matches": "Path, line and text of each match",
				"stopped_by": "matches or time when the search was cut short",
			},
			"fields": [
				{
					"name": "text",
					"label": "Text",
					"type": "String",
					"required": True,
					"help": "The text to search for.",
				},
				{
					"name": "apps",
					"label": "Apps",
					"type": "String",
					"required": True,
					"help": "Comma-separated: processa, one_fm, frappe_agile.",
				},
			],
		},
		{
			"value": "read_code_file",
			"label": "Read a code file",
			"description": "The text of one file under apps/, from this site's checkout.",
			"executionType": "Python Handler",
			"handlerPath": f"{HANDLER}.read_code_file",
			"output": {
				"path": "The file path",
				"content": "The file text",
				"trimmed": "True when the text was cut",
			},
			"fields": [
				{
					"name": "path",
					"label": "Path",
					"type": "String",
					"required": True,
					"help": "Relative to the apps folder, as search_code returned it.",
				}
			],
		},
	],
}


def execute():
	from processa.processa_connectors.seed import import_manifest

	import_manifest(TECHNICAL_RESEARCH_CONNECTOR, overwrite=False)
