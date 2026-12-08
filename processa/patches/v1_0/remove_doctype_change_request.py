import frappe

DOCTYPES = ("Doctype Change Request", "Doctype Change Approver")


def execute():
	"""Delete the Doctype Change Request doctype, its approvers table and every record of both."""
	for doctype in DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			frappe.db.delete(doctype)
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)
		frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{doctype}`")
