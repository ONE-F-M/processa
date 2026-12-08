# Lumina tool: create_sample_documents. The shape's arguments arrive in task_data.
def _create_sample_documents(frappe, _, task_data, result):
	doctype = task_data.get("doctype")
	documents = task_data.get("documents") or []
	submit = frappe.utils.sbool(task_data.get("submit"))
	direct = frappe.utils.sbool(task_data.get("direct"))
	attachment_url = task_data.get("attachment_url")
	attach_fields = task_data.get("attach_fields") or []
	defaults = task_data.get("defaults") or {}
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
		pdf_objects = [
			"<< /Type /Catalog /Pages 2 0 R >>",
			"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
			"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
		]
		sample_pdf = b"%PDF-1.4\n"
		pdf_offsets = []
		for number, pdf_object in enumerate(pdf_objects, 1):
			pdf_offsets.append(len(sample_pdf))
			sample_pdf += (str(number) + " 0 obj\n" + pdf_object + "\nendobj\n").encode()
		xref_rows = "".join(str(offset).zfill(10) + " 00000 n \n" for offset in pdf_offsets)
		sample_pdf += (
			"xref\n0 4\n0000000000 65535 f \n" + xref_rows + "trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n" + str(len(sample_pdf)) + "\n%%EOF\n"
		).encode()
		created = []
		errors = []
		ignored_fields = []
		direct_fallbacks = []
		queue = [(index, document, direct) for index, document in enumerate(documents)]
		while queue:
			index, document, use_direct = queue.pop(0)
			values = {**{field: value for field, value in defaults.items() if meta.has_field(field)}, **document}
			missing_fields = []
			missing_links = []
			if use_direct:
				for df in meta.fields:
					value = values.get(df.fieldname)
					if df.reqd and df.fieldtype not in layout_fields and df.fieldtype != "Attach" and not df.default and not df.fetch_from and value in (None, "", []):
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
				pending_files = []
				for df in meta.fields:
					if df.fieldtype == "Attach" and (df.reqd or df.fieldname in attach_fields) and not values.get(df.fieldname):
						file_url = attachment_url
						if not file_url:
							file_doc = frappe.get_doc(
								{"doctype": "File", "file_name": "sample_attachment.pdf", "content": sample_pdf, "is_private": 1}
							).insert()
							file_url = file_doc.file_url
							pending_files.append({"file": file_doc, "field": df.fieldname})
						values = {**values, df.fieldname: file_url}
				new_doc = frappe.get_doc({**values, "doctype": doctype})
				if use_direct:
					new_doc._set_defaults()
					new_doc.set_new_name()
					new_doc.set_parent_in_children()
					new_doc.set_user_and_timestamp()
					new_doc.db_insert()
					for child in new_doc.get_all_children():
						child.db_insert()
				else:
					new_doc.insert()
					ignored = [
						df.fieldname
						for df in meta.fields
						if df.permlevel and df.fieldname in values and frappe.utils.cstr(new_doc.get(df.fieldname)) != frappe.utils.cstr(values[df.fieldname])
					]
					if ignored:
						ignored_fields.append({"name": new_doc.name, "fields": ignored})
					if submit:
						new_doc.submit()
				for pending in pending_files if use_direct else []:
					file_doc = pending["file"]
					file_doc.attached_to_doctype = doctype
					file_doc.attached_to_name = new_doc.name
					file_doc.attached_to_field = pending["field"]
					file_doc.save()
				created.append(new_doc.name)
				if use_direct and not direct:
					direct_fallbacks.append(new_doc.name)
			except Exception as e:
				frappe.db.rollback(save_point=savepoint)
				if isinstance(e, frappe.PermissionError) and not use_direct:
					queue.append((index, document, True))
				else:
					errors.append({"index": index, "error": str(e) or type(e).__name__})
		result["output"] = {"doctype": doctype, "created": created, "errors": errors, "ignored_fields": ignored_fields, "direct_fallbacks": direct_fallbacks}

_create_sample_documents(frappe, _, task_data, result)
