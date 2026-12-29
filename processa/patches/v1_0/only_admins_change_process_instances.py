import frappe

RUN = "BPMN Process Instance"
ADMIN_ROLES = ("System Manager", "Process Owner")
CHANGE_RIGHTS = ("write", "create", "delete", "share", "export", "import")


def execute():
	"""Leave other roles and shares able to read a process instance, not change it."""
	for name in frappe.get_all(
		"Custom DocPerm", filters={"parent": RUN, "role": ["not in", ADMIN_ROLES]}, pluck="name"
	):
		frappe.db.set_value("Custom DocPerm", name, dict.fromkeys(CHANGE_RIGHTS, 0))
	for name in frappe.get_all("DocShare", filters={"share_doctype": RUN}, pluck="name"):
		frappe.db.set_value("DocShare", name, {"write": 0, "share": 0})
	frappe.clear_cache(doctype=RUN)
