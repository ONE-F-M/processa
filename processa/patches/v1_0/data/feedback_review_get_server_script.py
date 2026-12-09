# AI Feedback Review Tool - get_server_script. One Server Script's code and type.
# ruff: noqa: F821
LIMIT = 4000

script_name = str(task_data.get("script") or "").strip()
if not script_name or not frappe.db.exists("Server Script", script_name):
	result["error"] = _("No Server Script named {0}.").format(script_name)
else:
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	script = frappe.get_doc("Server Script", script_name)
	script.check_permission("read")
	result["script"] = script.name
	result["code"] = str(script.script or "")[:LIMIT]
	result["script_type"] = script.script_type
	result["reference_doctype"] = script.reference_doctype or ""
	result["modified"] = str(script.modified)
