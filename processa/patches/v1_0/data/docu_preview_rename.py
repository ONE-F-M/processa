# Docu: Preview Rename. An API script, /api/method/docu_preview_rename, called by DocuCanvas and by
# 'Docu: Rename Doctype'. Lists what stands in the way of renaming a custom DocType and where its name is used.
# It changes nothing. Names start with no underscore because the API sandbox refuses them.
# ruff: noqa: F821
old = (frappe.form_dict.get("old") or "").strip()
new = (frappe.form_dict.get("new") or "").strip()


# Who may change forms: System Manager, a role on the Docu Agent's allowed roles, or any Process Owner.
def may_change_forms():
	roles = frappe.get_all(
		"Has Role", filters={"parent": frappe.session.user, "parenttype": "User"}, pluck="role"
	)
	allowed = frappe.get_all(
		"AI Agent Allowed Role",
		filters={"parent": "Docu Agent", "parenttype": "AI Agent Configuration"},
		pluck="role",
	)
	return (
		frappe.session.user == "Administrator"
		or "System Manager" in roles
		or any(role in allowed for role in roles)
		or bool(frappe.db.exists("Process", {"process_owner": frappe.session.user}))
	)


def name_problems(old, new):
	problems = []
	if not frappe.db.exists("DocType", old):
		problems.append("DocType '" + old + "' does not exist.")
	elif not frappe.db.get_value("DocType", old, "custom"):
		problems.append("'" + old + "' is a standard DocType and cannot be renamed.")

	# The checks validate_doctype_ir applies to a new name: format, reserved names, and a name already taken.
	valid = (
		len(new) >= 2
		and new[0].isascii()
		and new[0].isalpha()
		and new[-1].isascii()
		and new[-1].isalnum()
		and all((char.isascii() and char.isalnum()) or char == " " for char in new)
	)
	if not valid:
		problems.append(
			"DocType name '" + new + "' is invalid - use letters, digits and single spaces, "
			"starting with a letter (e.g. 'Vehicle Inspection')."
		)
	if new in ("DocType", "DocField", "User", "Role", "Report", "Print Format"):
		problems.append("DocType name '" + new + "' collides with a Frappe core DocType.")
	if old == new:
		problems.append("The new name is the same as the old one.")
	elif old.lower() != new.lower() and frappe.db.exists("DocType", new):
		problems.append("A DocType named '" + new + "' already exists.")
	return problems


def name_references(old):
	if not frappe.db.exists("DocType", old):
		return []
	linked = ["Link", "Table", "Table MultiSelect"]
	return [
		{
			"label": "Link and Table fields",
			"count": frappe.db.count("DocField", {"fieldtype": ["in", linked], "options": old}),
		},
		{
			"label": "Custom Fields",
			"count": frappe.db.count("Custom Field", {"fieldtype": ["in", linked], "options": old}),
		},
		{
			"label": "Property Setters",
			"count": frappe.db.count("Property Setter", {"doc_type": old})
			+ frappe.db.count("Property Setter", {"property": "options", "value": old}),
		},
		{"label": "Custom DocPerm rows", "count": frappe.db.count("Custom DocPerm", {"parent": old})},
		{
			"label": "Process Doctype rows",
			"count": frappe.db.count("Process Doctype", {"document_type": old}),
		},
		{
			"label": "BPMN Process DocType rows",
			"count": frappe.db.count("BPMN Process DocType", {"doctype_name": old}),
		},
		{"label": "Client Scripts", "count": frappe.db.count("Client Script", {"dt": old})},
		{
			"label": "Records",
			"count": 0 if frappe.db.get_value("DocType", old, "issingle") else frappe.db.count(old),
		},
	]


if not may_change_forms():
	frappe.throw(_("You are not allowed to rename forms through Docu."), frappe.PermissionError)
if not old or not new:
	frappe.throw(_("Give the current name and the new name."))

frappe.flags["old"] = old
frappe.flags["new"] = new
frappe.flags["problems"] = name_problems(old, new)
frappe.flags["references"] = name_references(old)
