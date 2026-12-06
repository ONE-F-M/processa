# Technical Research Agent - Tool Find Prior Research. Technical Research docs and Work Items that mention every keyword.
# ruff: noqa: F821


def _main(frappe, _, task_data, result):
	MAX_RESULTS = 20
	PAGE_SIZE = 100
	MAX_PAGES = 20
	EXCERPT = 500

	keywords = str(task_data.get("keywords") or "").split()
	if not keywords:
		result["error"] = _("No keywords were given.")
	else:
		specs = (
			(
				"Technical Research",
				[
					"name",
					"title",
					"workflow_state",
					"report_document_link",
					"source_work_item",
					"summary",
					"new_approach",
				],
				["title", "summary", "new_approach"],
			),
			("Work Item", ["name", "title", "status", "sprint", "description"], ["title", "description"]),
		)
		found = {}
		for doctype, fields, searched in specs:
			found[doctype] = []
			or_filters = [[doctype, field, "like", "%" + keywords[0] + "%"] for field in searched]
			for page in range(MAX_PAGES):
				rows = frappe.get_list(
					doctype,
					fields=fields,
					or_filters=or_filters,
					order_by="modified desc",
					limit_start=page * PAGE_SIZE,
					limit_page_length=PAGE_SIZE,
				)
				for row in rows:
					text = " ".join(str(row.get(field) or "") for field in searched).lower()
					if all(word.lower() in text for word in keywords):
						found[doctype].append(row)
				if len(found[doctype]) >= MAX_RESULTS or len(rows) < PAGE_SIZE:
					break

		result["technical_research"] = [
			{
				"name": row.name,
				"title": row.title or "",
				"workflow_state": row.workflow_state or "",
				"report_link": row.report_document_link or "",
				"source_work_item": row.source_work_item or "",
				"summary": str(row.summary or "")[:EXCERPT],
				"new_approach": str(row.new_approach or "")[:EXCERPT],
			}
			for row in found["Technical Research"][:MAX_RESULTS]
		]
		result["work_items"] = [
			{
				"name": row.name,
				"title": row.title or "",
				"status": row.status or "",
				"sprint": row.sprint or "",
			}
			for row in found["Work Item"][:MAX_RESULTS]
		]


_main(frappe, _, task_data, result)
