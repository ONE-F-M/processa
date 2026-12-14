"""Move saved SpiffWorkflow specs and states from serializer format 1.4 to 1.5, the format SpiffWorkflow 3.2.0 reads.

In 1.5 an event-based gateway holds its branches' events and is the only task that waits; its branches stay MAYBE
until a message picks one. A state saved before the version key was written counts as 1.4. The rows convert in a
background job after the deploy restarts every process on 3.2.0; until then each row converts when it is loaded.
"""

import json
from importlib.metadata import version

import frappe
from frappe import _
from frappe.utils import create_batch
from packaging.version import Version

from processa.processa_engine.engine import migrate_state

UNFINISHED_STATUSES = ["Queued", "Active", "Errored", "Suspended"]
BATCH_SIZE = 200


def execute():
	installed = version("spiffworkflow")
	if Version(installed) < Version("3.2"):
		frappe.throw(
			_(
				"SpiffWorkflow {0} is installed, but this migration writes the 3.2.0 format. "
				"Run bench setup requirements processa first."
			).format(installed)
		)
	frappe.enqueue(
		"processa.patches.v1_0.migrate_spiff_states_to_3_2.migrate_saved_states",
		queue="long",
		timeout=7200,
		job_id="migrate_spiff_states_to_3_2",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def migrate_saved_states():
	"""Convert every model spec and unfinished instance state still at 1.4, committing each batch."""
	_migrate_doctype("BPMN Process Model", {}, "serialized_spec")
	_migrate_doctype("BPMN Process Instance", {"status": ["in", UNFINISHED_STATUSES]}, "workflow_state")


def _migrate_doctype(doctype: str, filters: dict, fieldname: str) -> None:
	names = frappe.get_all(doctype, filters=filters, pluck="name", order_by="name asc")
	for batch in create_batch(names, BATCH_SIZE):
		for row in frappe.get_all(doctype, filters={"name": ["in", batch]}, fields=["name", fieldname]):
			_migrate_field(doctype, row.name, fieldname, row.get(fieldname))
		frappe.db.commit()  # commit each batch so a run over every instance never holds one transaction


def _migrate_field(doctype: str, name: str, fieldname: str, value: str | None) -> None:
	if not value:
		return
	state = json.loads(value)
	if not migrate_state(state):
		return
	table = frappe.qb.DocType(doctype)
	# A request that saved the row after it was read already wrote it in 1.5, so leave that row alone.
	(
		frappe.qb.update(table)
		.set(table[fieldname], json.dumps(state))
		.where(table.name == name)
		.where(table[fieldname] == value)
	).run()
