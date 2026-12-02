# Docu: Rename Status. An API script, /api/method/docu_rename_status, that DocuCanvas polls while a rename runs.
# It reports done, failed or running, and changes nothing.
# ruff: noqa: F821
old = (frappe.form_dict.get("old") or "").strip()
new = (frappe.form_dict.get("new") or "").strip()
since = (frappe.form_dict.get("since") or "").strip()

# The preview is the gate for who may ask; its result is not needed here.
frappe.call("docu_preview_rename", old=old, new=new)  # nosemgrep


def rename_state(old, new, since):
	if frappe.db.exists("DocType", new) and not frappe.db.exists("DocType", old):
		return {
			"status": "done",
			"message": "",
			"modified": str(frappe.db.get_value("DocType", new, "modified")),
		}
	failures = frappe.get_all(
		"Error Log",
		filters={"method": "docu_rename:" + old, "creation": [">=", since]},
		pluck="error",
		order_by="creation desc",
		limit=1,
	)
	if failures:
		return {"status": "failed", "message": failures[0][:500], "modified": ""}
	return {"status": "running", "message": "", "modified": ""}


state = rename_state(old, new, since)
frappe.flags["status"] = state["status"]
frappe.flags["message"] = state["message"]
frappe.flags["modified"] = state["modified"]
frappe.flags["name"] = new
