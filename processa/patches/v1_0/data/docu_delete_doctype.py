# Docu: Delete Doctype (WI-003935). An API script, /api/method/docu_delete_doctype, called by DocuCanvas once the person
# has seen 'Docu: Preview Delete' and ticked 'Confirm data loss'. It asks the preview for the checks, so the two never
# disagree: the role gate, standard DocTypes, and every Link, Table or process-map reference that still uses it.
# ruff: noqa: F821
doctype = (frappe.form_dict.get("doctype") or "").strip()
confirm = str(frappe.form_dict.get("confirm") or "0").lower() in ("1", "true")

preview = frappe.call("docu_preview_delete", doctype=doctype)
if preview["refusal"]:
	frappe.throw(preview["refusal"], title=_("Cannot delete"))
if preview["blockers"]:
	frappe.throw(preview["warnings"][0], title=_("Cannot delete"))
if not confirm:
	frappe.throw(
		_(
			"Deleting {0} permanently removes {1} record(s) and cannot be undone. Confirm the deletion to proceed."
		).format(doctype, preview["total_records"]),
		title=_("Confirm data loss"),
	)

children = [child["name"] for child in preview["child_doctypes"]]
frappe.delete_doc("DocType", doctype, ignore_permissions=True)
for child in children:
	frappe.delete_doc("DocType", child, ignore_permissions=True)
for name in [doctype] + children:
	frappe.clear_cache(doctype=name)
frappe.clear_cache()

frappe.flags["status"] = "deleted"
frappe.flags["doctype"] = doctype
frappe.flags["deleted_child_doctypes"] = children
frappe.flags["record_count"] = preview["record_count"]
