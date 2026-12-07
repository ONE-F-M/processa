# Lumina tool: create_sample_documents. The shape's arguments arrive in task_data.
doctype = task_data.get("doctype")
documents = task_data.get("documents") or []
submit = frappe.utils.sbool(task_data.get("submit"))
max_documents = 25
allowed_instance_types = ("Local", "Staging", "BA")

problem = None
if frappe.db.get_single_value("Processa Settings", "instance_type") not in allowed_instance_types:
	problem = _("Sample data creation is only available on local and staging environments.")
elif not frappe.db.exists("DocType", doctype):
	problem = _("DocType {0} does not exist.").format(doctype)
elif not documents or len(documents) > max_documents:
	problem = _("Provide between 1 and {0} documents per call.").format(max_documents)
elif not frappe.has_permission(doctype, "create"):
	problem = _("You are not permitted to create {0}.").format(doctype)

if problem:
	result["output"] = {"error": problem}
else:
	created = []
	errors = []
	for index, values in enumerate(documents):
		savepoint = "sample_document_" + str(index)
		frappe.db.savepoint(savepoint)
		try:
			new_doc = frappe.get_doc({**values, "doctype": doctype}).insert()
			if submit:
				new_doc.submit()
			created.append(new_doc.name)
		except Exception as e:
			frappe.db.rollback(save_point=savepoint)
			errors.append({"index": index, "error": str(e)})
	result["output"] = {"doctype": doctype, "created": created, "errors": errors}
