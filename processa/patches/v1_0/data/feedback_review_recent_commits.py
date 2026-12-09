# AI Feedback Review Tool - recent_commits. Commits on staging that touched a path after a date, from GitHub.
# ruff: noqa: F821
LIMIT = 4000

repo = str(task_data.get("repo") or "").strip()
path = str(task_data.get("path") or "").strip().strip("/")
since = str(task_data.get("since") or "").strip()
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
token = frappe.get_single("Processa Settings").get_password("github_token", raise_exception=False)
if not repo.replace("-", "").replace("_", "").replace(".", "").isalnum():
	result["error"] = _("{0} is not a repository name.").format(repo)
elif not path or not since:
	result["error"] = _("A file path and a date are both needed.")
elif not token:
	result["error"] = _("No GitHub Access Token is set in Processa Settings.")
else:
	try:
		commits = frappe.integrations.utils.make_get_request(
			"https://api.github.com/repos/ONE-F-M/" + repo + "/commits",
			headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"},
			params={"sha": "staging", "path": path, "since": str(frappe.utils.getdate(since)) + "T00:00:00Z"},
		)
		result["commits"] = [
			{
				"sha": row["sha"][:12],
				"date": row["commit"]["committer"]["date"],
				"message": row["commit"]["message"][:LIMIT],
			}
			for row in commits
		]
	except Exception as exc:
		result["error"] = _("GitHub returned an error: {0}").format(str(exc)[:LIMIT])
