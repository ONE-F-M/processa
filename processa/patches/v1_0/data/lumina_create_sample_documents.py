# Lumina tool: create_sample_documents. The shape's arguments arrive in task_data.
doctype = task_data.get("doctype")
documents = task_data.get("documents") or []
submit = frappe.utils.sbool(task_data.get("submit"))
direct = frappe.utils.sbool(task_data.get("direct"))
max_documents = 25
allowed_instance_types = ("Local", "Staging", "BA")
layout_fields = ("Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading", "Image", "Fold")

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
	meta = frappe.get_meta(doctype)
	created = []
	errors = []
	for index, values in enumerate(documents):
		missing_fields = []
		missing_links = []
		if direct:
			for df in meta.fields:
				value = values.get(df.fieldname)
				if df.reqd and df.fieldtype not in layout_fields and not df.default and not df.fetch_from and value in (None, "", []):
					missing_fields.append(df.fieldname)
				elif df.fieldtype == "Link" and value and not frappe.db.exists(df.options, value):
					missing_links.append({"field": df.fieldname, "doctype": df.options, "value": value})
		if missing_fields or missing_links:
			parts = []
			if missing_fields:
				parts.append(_("Missing mandatory fields: {0}").format(", ".join(missing_fields)))
			for link in missing_links:
				parts.append(_("{0} {1} does not exist (field {2})").format(link["doctype"], link["value"], link["field"]))
			errors.append({"index": index, "error": "; ".join(parts), "missing_fields": missing_fields, "missing_links": missing_links})
			continue

		savepoint = "sample_document_" + str(index)
		frappe.db.savepoint(savepoint)
		try:
			new_doc = frappe.get_doc({**values, "doctype": doctype})
			if direct:
				new_doc._set_defaults()
				new_doc.set_new_name()
				new_doc.set_parent_in_children()
				new_doc.set_user_and_timestamp()
				new_doc.db_insert()
				for child in new_doc.get_all_children():
					child.db_insert()
			else:
				new_doc.insert()
				if submit:
					new_doc.submit()
			created.append(new_doc.name)
		except Exception as e:
			frappe.db.rollback(save_point=savepoint)
			errors.append({"index": index, "error": str(e)})
	result["output"] = {"doctype": doctype, "created": created, "errors": errors}
