# Docu: Preview Delete. An API script, /api/method/docu_preview_delete, called by DocuCanvas and by
# 'Docu: Delete Doctype'. Lists what deleting a custom DocType would lose and what still uses it. It changes nothing.
# Names start with no underscore because the API sandbox refuses them.
# ruff: noqa: F821
def fmt(text, *args):
	for i, value in enumerate(args):
		text = text.replace("{%d}" % i, str(value))
	return text


doctype = (frappe.form_dict.get("doctype") or "").strip()

# Who may delete: System Manager or a role on the Docu Agent's allowed roles. A Process Owner alone is not enough.
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
roles = frappe.get_all(
	"Has Role", filters={"parent": frappe.session.user, "parenttype": "User"}, pluck="role"
)
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
allowed = frappe.get_all(
	"AI Agent Allowed Role",
	filters={"parent": "Docu Agent", "parenttype": "AI Agent Configuration"},
	pluck="role",
)
may = frappe.session.user != "Guest" and (
	frappe.session.user == "Administrator"
	or "System Manager" in roles
	or any(role in allowed for role in roles)
)
if not may:
	frappe.throw(_("You are not allowed to delete DocTypes through Docu."), frappe.PermissionError)
if not doctype or not frappe.db.exists("DocType", doctype):
	frappe.throw(fmt(_("DocType {0} was not found."), doctype), frappe.DoesNotExistError)

linking = ["Link", "Table", "Table MultiSelect"]
refusal = None
if not frappe.db.get_value("DocType", doctype, "custom"):
	refusal = fmt(_("{0} is a standard DocType and cannot be deleted."), doctype)

# Inline child DocTypes Docu made for this parent: custom child tables named after it and used by no other DocType.
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
candidates = frappe.get_all(
	"DocField",
	filters={"parent": doctype, "parenttype": "DocType", "fieldtype": ["in", ["Table", "Table MultiSelect"]]},
	pluck="options",
)
children = []
for option in candidates:
	if not option or option == doctype or option in children or not frappe.db.exists("DocType", option):
		continue
	if not (
		frappe.db.get_value("DocType", option, "custom") and frappe.db.get_value("DocType", option, "istable")
	):
		continue
	if not option.startswith(doctype + " "):
		continue
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	elsewhere = frappe.get_all(
		"DocField",
		filters={"options": option, "fieldtype": ["in", linking], "parenttype": "DocType"},
		pluck="parent",
	) + frappe.get_all(
		"Custom Field", filters={"options": option, "fieldtype": ["in", linking]}, pluck="dt"
	)
	if any(parent != doctype and parent != option for parent in elsewhere):
		continue
	children.append(option)

group = [doctype] + children
link_fields = []
for row in frappe.get_all(
	"DocField",
	filters={"options": ["in", group], "fieldtype": ["in", linking], "parenttype": "DocType"},
	fields=["parent", "fieldname", "fieldtype", "label", "options"],
	order_by="parent asc, idx asc",
):
	if row.parent not in group:
		link_fields.append(
			{
				"doctype": row.parent,
				"fieldname": row.fieldname,
				"fieldtype": row.fieldtype,
				"label": row.label or row.fieldname,
				"points_to": row.options,
			}
		)
for row in frappe.get_all(
	"Custom Field",
	filters={"options": ["in", group], "fieldtype": ["in", linking]},
	fields=["dt", "fieldname", "fieldtype", "label", "options"],
	order_by="dt asc, idx asc",
):
	if row.dt not in group:
		link_fields.append(
			{
				"doctype": row.dt,
				"fieldname": row.fieldname,
				"fieldtype": row.fieldtype,
				"label": row.label or row.fieldname,
				"points_to": row.options,
			}
		)

process_references = []
for row in frappe.get_all(
	"Process Doctype", filters={"document_type": doctype}, fields=["parent"], order_by="parent asc"
):
	process_references.append({"type": "Process", "name": row.parent, "via": "Process Doctype"})
for row in frappe.get_all(
	"BPMN Process DocType",
	filters={"doctype_name": doctype},
	fields=["parent", "parenttype"],
	order_by="parent asc",
):
	process_references.append({"type": row.parenttype, "name": row.parent, "via": "BPMN Process DocType"})


child_doctypes = []
for child in children:
	child_doctypes.append({"name": child, "record_count": frappe.db.count(child)})
# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
record_count = 0 if frappe.db.get_value("DocType", doctype, "issingle") else frappe.db.count(doctype)
lost = record_count + sum(child["record_count"] for child in child_doctypes)

blockers = [
	fmt(_("{0} field “{1}” in {2}"), r["fieldtype"], r["label"], r["doctype"]) for r in link_fields
] + [
	fmt(_("{0} {1} (listed through {2})"), r["type"], r["name"], r["via"]) for r in process_references
]
if refusal:
	warnings = [refusal]
elif blockers:
	warnings = [
		fmt(_("{0} cannot be deleted while it is still in use by:"), doctype)
		+ "<br>"
		+ "<br>".join(blockers)
	]
else:
	warnings = [
		fmt(_("Deleting {0} permanently removes {1} record(s) and cannot be undone."), doctype, lost)
	]

frappe.flags["doctype"] = doctype
frappe.flags["refusal"] = refusal
frappe.flags["record_count"] = record_count
frappe.flags["child_doctypes"] = child_doctypes
frappe.flags["link_fields"] = link_fields
frappe.flags["process_references"] = process_references
frappe.flags["blockers"] = blockers
frappe.flags["deletable"] = not refusal and not blockers
frappe.flags["destructive"] = True
frappe.flags["total_records"] = lost
frappe.flags["warnings"] = warnings
