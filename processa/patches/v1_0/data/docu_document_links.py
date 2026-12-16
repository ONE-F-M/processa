# Docu: Document Links. An API script, /api/method/docu_document_links, called by DocuCanvas.
# With no 'links' it returns the DocType's saved Document Links. With 'links' it checks them and says what would
# change; once confirmed it writes them: onto the DocType for a custom form, through Customize Form for a standard one.
# Names start with no underscore because the API sandbox refuses them.
# ruff: noqa: F821
doctype = (frappe.form_dict.get("doctype") or "").strip()
raw_links = frappe.form_dict.get("links")
confirm = str(frappe.form_dict.get("confirm") or "0").lower() in ("1", "true")

TABLE_FIELDTYPES = ("Table", "Table MultiSelect")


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


def clean(row):
	return {
		"link_doctype": (row.get("link_doctype") or "").strip(),
		"link_fieldname": (row.get("link_fieldname") or "").strip(),
		"group": (row.get("group") or "").strip(),
		"parent_doctype": (row.get("parent_doctype") or "").strip(),
		"table_fieldname": (row.get("table_fieldname") or "").strip(),
	}


def key_of(row):
	return (row["link_doctype"], row["link_fieldname"], row["parent_doctype"], row["table_fieldname"])


def saved_links():
	meta = frappe.get_meta(doctype, cached=False)
	return [clean(row.as_dict()) for row in meta.links]


def link_problems(rows):
	if not isinstance(rows, list):
		return ["The connections must be a list."]
	problems = []
	seen = []
	number = 0
	for raw in rows:
		number = number + 1
		where = "Connection " + str(number) + ": "
		if not isinstance(raw, dict):
			problems.append(where + "write it as {link_doctype, link_fieldname, group}.")
			continue
		row = clean(raw)
		if key_of(row) in seen:
			problems.append(where + "it is listed twice.")
		seen.append(key_of(row))
		target = row["link_doctype"]
		if not target or not frappe.db.exists("DocType", target):
			problems.append(where + "there is no DocType named '" + target + "'.")
			continue
		field = frappe.get_meta(target).get_field(row["link_fieldname"]) if row["link_fieldname"] else None
		if not field or field.fieldtype != "Link" or field.options != doctype:
			problems.append(
				where
				+ "'"
				+ row["link_fieldname"]
				+ "' on "
				+ target
				+ " is not a Link field to "
				+ doctype
				+ "."
			)
		if row["table_fieldname"] or row["parent_doctype"]:
			parent = row["parent_doctype"]
			table = row["table_fieldname"]
			table_field = None
			if parent and table and frappe.db.exists("DocType", parent):
				table_field = frappe.get_meta(parent).get_field(table)
			if (
				not table_field
				or table_field.fieldtype not in TABLE_FIELDTYPES
				or table_field.options != target
			):
				problems.append(
					where + "'" + table + "' on '" + parent + "' is not a table of " + target + "."
				)
	return problems


def as_doc_row(row):
	return dict(row, is_child_table=1 if row["table_fieldname"] else 0)


def write_custom(rows):
	doc = frappe.get_doc("DocType", doctype)
	doc.set("links", [])
	for row in rows:
		doc.append("links", as_doc_row(row))
	doc.save(ignore_permissions=True)  # the caller was checked above


def write_standard(rows):
	form = frappe.get_doc("Customize Form")
	form.doc_type = doctype
	form.fetch_to_customize()
	for row in rows:
		form.append("links", as_doc_row(row))
	form.hide_success = True
	form.save_customization()


def signature(rows):
	return sorted(row["group"] + "|" + "|".join(key_of(row)) for row in rows)


def read_links():
	frappe.flags["links"] = saved_links() if frappe.db.exists("DocType", doctype) else []


def check_and_write_links():
	parsed = json.loads(raw_links) if isinstance(raw_links, str) else raw_links
	problems = link_problems(parsed)
	if problems:
		frappe.throw("<br>".join(problems))
	wanted = [clean(row) for row in parsed]
	exists = bool(frappe.db.exists("DocType", doctype))
	current = saved_links() if exists else []
	custom = not exists or bool(frappe.db.get_value("DocType", doctype, "custom"))
	current_keys = [key_of(row) for row in current]
	wanted_keys = [key_of(row) for row in wanted]
	new_rows = [row for row in wanted if key_of(row) not in current_keys]
	dropped = [row for row in current if custom and key_of(row) not in wanted_keys]
	changed = bool(new_rows or dropped) or (custom and signature(wanted) != signature(current))
	line = (
		"Connections: " + str(len(new_rows)) + " new, " + str(len(wanted) - len(new_rows)) + " already there"
	)
	if dropped:
		line = line + ", " + str(len(dropped)) + " removed"
	frappe.flags["preview"] = [line + "."] if wanted or dropped else []
	if confirm and changed:
		if not exists:
			frappe.throw(_("Save the DocType before adding its connections."))
		if custom:
			write_custom(wanted)
		else:
			write_standard(new_rows)
	frappe.flags["modified"] = str(frappe.db.get_value("DocType", doctype, "modified"))


if not may_change_forms():
	frappe.throw(_("You are not allowed to change forms through Docu."), frappe.PermissionError)

if raw_links in (None, ""):
	read_links()
else:
	check_and_write_links()
