# AI Feedback Review Tool - recent_map_changes. A map's versions and its Server Script edits after a date.
# ruff: noqa: F821
from processa.processa_engine.maps.references import extract_bpmn_references

LIMIT = 4000

model = str(task_data.get("model") or "").strip()
since = str(task_data.get("since") or "").strip()
if not model or not frappe.db.exists("BPMN Process Model", model):
	result["error"] = _("No process model named {0}.").format(model)
elif not since:
	result["error"] = _("A date is needed.")
else:
	since = str(frappe.utils.getdate(since))
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	result["diagram_versions"] = [
		{
			"name": row.name,
			"version_name": row.version_name or "",
			"snapshot_type": row.snapshot_type or "",
			"saved_by": row.owner,
			"saved_at": str(row.creation),
		}
		for row in frappe.get_list(
			"BPMN Diagram Version",
			filters={"model": model, "creation": [">", since]},
			fields=["name", "version_name", "snapshot_type", "owner", "creation"],
			order_by="creation desc",
			limit_page_length=0,
		)
	]
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	bpmn_xml = frappe.db.get_value("BPMN Process Model", model, "bpmn_xml")
	scripts = sorted(extract_bpmn_references(bpmn_xml)["server_scripts"]) if bpmn_xml else []
	edits = []
	if scripts:
		# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
		edits = frappe.get_list(
			"Version",
			filters={"ref_doctype": "Server Script", "docname": ["in", scripts], "creation": [">", since]},
			fields=["docname", "owner", "creation", "data"],
			order_by="creation desc",
			limit_page_length=0,
		)
	result["server_scripts"] = scripts
	result["script_edits"] = [
		{
			"script": row.docname,
			"edited_by": row.owner,
			"edited_at": str(row.creation),
			"change": str(row.data or "")[:LIMIT],
		}
		for row in edits
	]
