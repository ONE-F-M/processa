# Docu: Rename Doctype. An API script, /api/method/docu_rename_doctype, called by DocuCanvas once the person
# has seen 'Docu: Preview Rename' and confirmed. It checks, then queues 'Docu: Run Rename' on the long queue.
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

# One job per DocType: a second click while it runs queues nothing.
frappe.enqueue(
	"docu_run_rename",
	queue="long",
	timeout=3600,
	job_id="docu_rename:" + old,
	deduplicate=True,
	old=old,
	new=new,
)

frappe.flags["status"] = "queued"
frappe.flags["name"] = new
frappe.flags["started"] = str(frappe.utils.now())
