import frappe

from processa.processa_engine.runtime.common import store_spec

RUN = "BPMN Process Instance"


def execute():
	"""Give every existing instance a stored copy of the spec it holds."""
	frappe.db.auto_commit_on_many_writes = 1
	last = ""
	while rows := frappe.get_all(
		RUN,
		filters={"name": [">", last], "compiled_spec": ["is", "not set"]},
		fields=["name", "serialized_spec"],
		order_by="name asc",
		limit=500,
	):
		for row in rows:
			name = store_spec(row.serialized_spec)
			frappe.db.set_value(RUN, row.name, "compiled_spec", name, update_modified=False)
		last = rows[-1].name
	frappe.db.auto_commit_on_many_writes = 0
