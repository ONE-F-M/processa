# Docu: Rename Doctype. An API script, /api/method/docu_rename_doctype, called by DocuCanvas once the person
# has seen 'Docu: Preview Rename' and confirmed. It asks the preview for the checks, so the two never disagree.
# ruff: noqa: F821
old = (frappe.form_dict.get("old") or "").strip()
new = (frappe.form_dict.get("new") or "").strip()
confirm = str(frappe.form_dict.get("confirm") or "0").lower() in ("1", "true")

# The preview also refuses a person who may not change forms; frappe.call is given a fixed script name.
preview = frappe.call("docu_preview_rename", old=old, new=new)  # nosemgrep
if preview["problems"]:
	frappe.throw(_("The form cannot be renamed:") + "<br>" + "<br>".join(preview["problems"]))
if not confirm:
	frappe.throw(
		_("Renaming") + " " + old + " " + _("changes every place it is used. Preview it, then confirm.")
	)

# Frappe moves the table and the records and rewrites every Link, Table and child-table reference, the Custom Fields,
# Property Setters and Custom DocPerm rows, and the Process Doctype and BPMN Process DocType rows, which are Links.
frappe.rename_doc("DocType", old, new, ignore_permissions=True)  # the preview checked the caller
# The List View script is named after the DocType; left alone, Docu would not find it and would make a second one.
if frappe.db.exists("Client Script", old + "-List"):
	frappe.rename_doc(
		"Client Script",
		old + "-List",
		new + "-List",
		force=True,
		ignore_permissions=True,  # same check
	)


def modified_on(name):
	return str(frappe.db.get_value("DocType", name, "modified"))


frappe.flags["name"] = new
frappe.flags["modified"] = modified_on(new)
