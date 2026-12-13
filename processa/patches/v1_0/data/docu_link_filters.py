# Docu: Link Filters. An API script, /api/method/docu_link_filters, called by DocuCanvas.
# With no 'changes' it returns each Link field's saved filters. With 'changes' it checks them and, once confirmed,
# writes them: onto the DocType for a custom form, onto the Custom Field, or as a Property Setter for a standard field.
# Names start with no underscore because the API sandbox refuses them.
# ruff: noqa: F821
doctype = (frappe.form_dict.get("doctype") or "").strip()
raw_changes = frappe.form_dict.get("changes")
confirm = str(frappe.form_dict.get("confirm") or "0").lower() in ("1", "true")

OPERATORS = ("=", "!=", ">", "<", ">=", "<=", "like", "not like", "in", "not in", "is", "between")
STANDARD_COLUMNS = ("name", "owner", "creation", "modified", "modified_by", "docstatus", "idx")
NO_VALUE_FIELDS = ("Section Break", "Column Break", "Tab Break", "HTML", "Heading", "Button")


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


def parse_filters(raw):
	if raw in (None, "", "[]"):
		return []
	if isinstance(raw, str):
		return json.loads(raw)
	return raw


def filter_problems(label, target, raw):
	try:
		rows = parse_filters(raw)
	except ValueError:
		return ["'" + label + "': the link filters are not valid JSON."]
	if not isinstance(rows, list):
		return ["'" + label + "': the link filters must be a list of filters."]
	if not rows:
		return []
	if not frappe.db.exists("DocType", target):
		return ["'" + label + "': there is no DocType named '" + target + "' to filter."]
	meta = frappe.get_meta(target)
	problems = []
	number = 0
	for row in rows:
		number = number + 1
		where = "'" + label + "' filter " + str(number) + ": "
		if not isinstance(row, list) or len(row) != 4:
			problems.append(where + "write it as [DocType, fieldname, operator, value].")
			continue
		fieldname = row[1]
		operator = row[2]
		value = row[3]
		if row[0] != target:
			problems.append(where + "the DocType must be " + target + ".")
		field = meta.get_field(fieldname) if isinstance(fieldname, str) else None
		if fieldname not in STANDARD_COLUMNS and (not field or field.fieldtype in NO_VALUE_FIELDS):
			problems.append(where + target + " has no field '" + str(fieldname) + "'.")
		if operator not in OPERATORS:
			problems.append(where + "'" + str(operator) + "' is not a filter operator.")
		if isinstance(value, str) and value.startswith("eval:"):
			problems.append(where + "a value cannot depend on other fields of the form.")
	return problems


def normal(raw):
	rows = parse_filters(raw)
	return json.dumps(rows) if rows else ""


def save_filters(fieldname, value):
	if frappe.db.get_value("DocType", doctype, "custom"):
		if not value:
			# A JSON column refuses "", and saving a DocType skips NULL fields, so the row is cleared first.
			frappe.db.set_value("DocField", {"parent": doctype, "fieldname": fieldname}, "link_filters", None)
		doc = frappe.get_doc("DocType", doctype)
		for df in doc.fields:
			if df.fieldname == fieldname and value:
				df.link_filters = value
		doc.save(ignore_permissions=True)  # the caller was checked above
		return
	custom_field = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname})
	if custom_field:
		doc = frappe.get_doc("Custom Field", custom_field)
		doc.link_filters = value or None
		doc.save(ignore_permissions=True)  # same check
		return
	setter = doctype + "-" + fieldname + "-link_filters"
	if not value:
		if frappe.db.exists("Property Setter", setter):
			frappe.delete_doc("Property Setter", setter, ignore_permissions=True)  # same check
		return
	if frappe.db.exists("Property Setter", setter):
		doc = frappe.get_doc("Property Setter", setter)
		doc.value = value
		doc.save(ignore_permissions=True)  # same check
		return
	frappe.get_doc(
		{
			"doctype": "Property Setter",
			"doctype_or_field": "DocField",
			"doc_type": doctype,
			"field_name": fieldname,
			"property": "link_filters",
			"property_type": "JSON",
			"value": value,
		}
	).insert(ignore_permissions=True)  # same check


def save_changed(changes):
	for change in changes:
		df = frappe.get_meta(doctype).get_field(change["fieldname"])
		if df and df.fieldtype == "Link" and normal(change.get("link_filters")) != normal(df.link_filters):
			save_filters(change["fieldname"], normal(change.get("link_filters")))


if not may_change_forms():
	frappe.throw(_("You are not allowed to change forms through Docu."), frappe.PermissionError)

if raw_changes in (None, ""):
	saved = {}
	if frappe.db.exists("DocType", doctype):
		for df in frappe.get_meta(doctype).fields:
			if df.fieldtype == "Link" and df.link_filters:
				saved[df.fieldname] = df.link_filters
	frappe.flags["filters"] = saved
else:
	changes = json.loads(raw_changes) if isinstance(raw_changes, str) else raw_changes
	problems = []
	for change in changes:
		label = change.get("fieldname") or "?"
		problems = problems + filter_problems(
			label, (change.get("options") or "").strip(), change.get("link_filters")
		)
	if problems:
		frappe.throw("<br>".join(problems))
	if confirm:
		save_changed(changes)
	# nosemgrep: frappe-semgrep-rules.rules.frappe-breaks-multitenancy
	frappe.flags["modified"] = str(frappe.db.get_value("DocType", doctype, "modified"))
