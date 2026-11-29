"""A Work Item gets its Target App and Branch from the pull request when a developer opens one.

Target App and Branch only show on a Work Item when Orchestrator is ticked, so a Work Item a developer works on has them empty, and
the Testing Agent's sandbox steps then answer "needs target_app, git_branch, and work_item_description". Set PR Link runs when the
pull request webhook arrives and already writes pr_link; it now also fills the two fields when they are empty:

- Target App: the GitHub Repository record for the pull request's repository. Two records can point at one repository (processa and
  one_bpmn), so the one named like the repository wins.
- Branch: the pull request's base branch, when the webhook carries it and it is one of the branches the field allows.

A value already on the Work Item is never changed."""

import frappe

NAME = "Set PR Link"
ANCHOR = '    frappe.db.set_value("Work Item", context_docname, "pr_link", pr_url)\n'
FILL = '''    # A developer's Work Item has no Target App or Branch (the fields only show for the orchestrator): take them from the pull request.
    import re

    _wi = frappe.db.get_value("Work Item", context_docname, ["target_app", "git_branch"], as_dict=True) or {}
    _m = re.match(r"https?://github\\.com/([^/\\s]+)/([^/\\s]+?)(?:\\.git)?/pull/\\d+", pr_url)
    if _m and not _wi.get("target_app"):
        _repos = frappe.get_all("GitHub Repository", filters={"html_url": ["like", "https://github.com/" + _m.group(1) + "/" + _m.group(2) + "%"]}, pluck="name")
        _app = _m.group(2) if _m.group(2) in _repos else (_repos[0] if _repos else "")
        if _app:
            frappe.db.set_value("Work Item", context_docname, "target_app", _app)
    _base = (task_data.get("base_branch") or "").strip()
    _allowed = (frappe.get_meta("Work Item").get_field("git_branch").options or "").split("\\n")
    if _base and _base in _allowed and not _wi.get("git_branch"):
        frappe.db.set_value("Work Item", context_docname, "git_branch", _base)
'''


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	if not script or "target_app" in script or ANCHOR not in script:
		return
	frappe.db.set_value("Server Script", NAME, "script", script.replace(ANCHOR, ANCHOR + FILL))
