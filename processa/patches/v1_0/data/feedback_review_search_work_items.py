# AI Feedback Review Tool - search_work_items. Production Work Items in project AI that mention the keywords.
# ruff: noqa: F821
LIMIT = 4000

keywords = str(task_data.get("keywords") or "").strip()
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
settings = frappe.get_single("Processa Settings")
base_url = str(settings.production_url or "").rstrip("/")
api_key = settings.get_password("production_api_key", raise_exception=False)
api_secret = settings.get_password("production_api_secret", raise_exception=False)
if not keywords:
	result["error"] = _("No keywords were given.")
elif not settings.connect_to_production:
	result["error"] = _("Connect to Production is off in Processa Settings, so no Work Items were searched.")
elif not (base_url and api_key and api_secret):
	result["error"] = _("The production URL, API key and API secret must all be set in Processa Settings.")
else:
	headers = {"Authorization": "token " + api_key + ":" + api_secret}
	matching = [["title", "like", "%" + keywords + "%"], ["description", "like", "%" + keywords + "%"]]
	recent = str(frappe.utils.add_days(frappe.utils.nowdate(), -30))
	work_items = []
	try:
		for status_filters in (
			[["project", "=", "AI"], ["status", "!=", "Done"]],
			[["project", "=", "AI"], ["status", "=", "Done"], ["modified", ">=", recent]],
		):
			reply = frappe.integrations.utils.make_get_request(
				base_url + "/api/resource/Work Item",
				headers=headers,
				params={
					"fields": frappe.as_json(["name", "title", "status", "sprint", "modified"]),
					"filters": frappe.as_json(status_filters),
					"or_filters": frappe.as_json(matching),
					"order_by": "modified desc",
					"limit_page_length": 50,
				},
			)
			work_items.extend(reply["data"])
		result["work_items"] = [
			{
				"name": row["name"],
				"title": str(row.get("title") or "")[:LIMIT],
				"status": row.get("status") or "",
				"sprint": row.get("sprint") or "",
				"modified": row.get("modified") or "",
			}
			for row in work_items
		]
	except Exception as exc:
		result["error"] = _("Production returned an error: {0}").format(str(exc)[:LIMIT])
