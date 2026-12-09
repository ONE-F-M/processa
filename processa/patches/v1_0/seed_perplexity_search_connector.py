"""Seed the "perplexity_search" connector: web search through Perplexity's Search API. The key is entered by hand on each site."""

PERPLEXITY_SEARCH_CONNECTOR = {
	"connectorId": "perplexity_search",
	"label": "Perplexity Search",
	"description": "Web search through the Perplexity Search API (5 USD per 1,000 requests). Enter the API key as the connector's Auth Secret.",
	"execution": {
		"type": "HTTP Request",
		"baseUrl": "https://api.perplexity.ai",
		"timeout": 30,
		"auth": {"type": "Bearer Token", "source": "On this connector"},
	},
	"operations": [
		{
			"value": "search",
			"label": "Search the web",
			"description": "Up to five queries in one request. Returns results with title, url, snippet and date for each.",
			"executionType": "HTTP Request",
			"http": {
				"method": "POST",
				"url": "/search",
				"contentType": "application/json",
				"body": '{"query": {{ (params.query or "").splitlines() | map("trim") | select | list | tojson }}, '
				'"max_results": {{ (params.max_results or 10) | int }}'
				'{% if params.search_domain_filter %}, "search_domain_filter": '
				'{{ params.search_domain_filter.split(",") | map("trim") | select | list | tojson }}{% endif %}}',
				"responseMap": {"results": "results"},
			},
			"fields": [
				{"name": "query", "label": "Query", "type": "Text", "required": True, "help": "One query, or up to five separated by new lines."},
				{"name": "max_results", "label": "Max results", "type": "String", "required": False, "help": "1 to 20. 10 by default."},
				{"name": "search_domain_filter", "label": "Domain filter", "type": "Text", "required": False, "help": "Up to 20 domains, separated by commas."},
			],
		}
	],
}


def execute():
	from processa.processa_connectors.seed import import_manifest

	import_manifest(PERPLEXITY_SEARCH_CONNECTOR, overwrite=False)
