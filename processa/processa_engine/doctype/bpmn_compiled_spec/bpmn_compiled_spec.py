from frappe.model.document import Document


class BPMNCompiledSpec(Document):
	"""A compiled spec a process instance runs on; only the engine writes it."""
