# Docu: Run Rename. An API script that the long-queue job from 'Docu: Rename Doctype' runs; it does the rename.
# ruff: noqa: F821
old = (frappe.form_dict.get("old") or "").strip()
new = (frappe.form_dict.get("new") or "").strip()

# Same gate as the preview, so calling this script directly cannot skip the checks.
preview = frappe.call("docu_preview_rename", old=old, new=new)  # nosemgrep
if preview["problems"]:
	frappe.throw(_("The form cannot be renamed:") + "<br>" + "<br>".join(preview["problems"]))

try:
	frappe.rename_doc("DocType", old, new, ignore_permissions=True)  # the preview checked the caller
	# The List View script is named after the DocType; left alone, Docu would not find it.
	if frappe.db.exists("Client Script", old + "-List"):
		frappe.rename_doc(
			"Client Script",
			old + "-List",
			new + "-List",
			force=True,
			ignore_permissions=True,  # same check
		)
except Exception as error:
	frappe.db.rollback()
	frappe.log_error(title="docu_rename:" + old, message=str(error))
	frappe.db.commit()  # nosemgrep - the failure note has to outlive the failed job
	raise
