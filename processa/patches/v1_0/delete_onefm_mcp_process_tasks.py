import frappe

PREFIX = "onefm_mcp."


def execute():
	"""Delete the Process Tasks and Methods that call onefm_mcp code, and the Scheduled Job Types they run."""
	# Process Task and Method belong to one_fm, which a site may not have
	if not (frappe.db.exists("DocType", "Process Task") and frappe.db.exists("DocType", "Method")):
		return

	tasks = frappe.get_all(
		"Process Task", filters={"method": ["like", PREFIX + "%"]}, fields=["name", "method"]
	)
	methods = {task.method for task in tasks}
	for job in frappe.get_all("Scheduled Job Type", filters={"method": ["in", list(methods)]}, pluck="name"):
		frappe.delete_doc("Scheduled Job Type", job)
	for task in tasks:
		frappe.delete_doc("Process Task", task.name)
	for method in frappe.get_all("Method", filters={"name": ["like", PREFIX + "%"]}, pluck="name"):
		frappe.delete_doc("Method", method)
