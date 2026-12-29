import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import store_compiled_specs_for_instances
from processa.processa_engine.runtime.common import instance_spec, store_spec

RUN = "BPMN Process Instance"
DEPLOYED = {"script_task_extensions": {"task": {"serverScript": "Deployed"}}}
EDITED = {"script_task_extensions": {"task": {"serverScript": "Edited"}}}


class TestCompiledSpec(FrappeTestCase):
	def test_editing_the_instance_copy_does_not_change_what_the_engine_reads(self):
		run = make_run(compiled_spec=store_spec(json.dumps(DEPLOYED)))

		run.db_set("serialized_spec", json.dumps(EDITED))

		self.assertEqual(instance_spec(run.reload()), DEPLOYED)

	def test_an_instance_cannot_be_pointed_at_another_spec(self):
		run = make_run(compiled_spec=store_spec(json.dumps(DEPLOYED)))
		run.compiled_spec = store_spec(json.dumps(EDITED))

		with self.assertRaises(frappe.CannotChangeConstantError):
			run.save(ignore_permissions=True)  # test fixture

	def test_the_patch_stores_the_spec_each_instance_holds(self):
		run = make_run(serialized_spec=json.dumps(DEPLOYED))

		store_compiled_specs_for_instances.execute()

		run.reload()
		self.assertEqual(run.compiled_spec, store_spec(run.serialized_spec))
		self.assertEqual(instance_spec(run), DEPLOYED)

	def test_the_patch_handles_more_instances_than_one_transaction_allows(self):
		runs = [make_run(serialized_spec=json.dumps(DEPLOYED)) for _ in range(5)]

		with (
			patch.object(frappe.db, "MAX_WRITES_PER_TRANSACTION", 2),
			patch.object(frappe.db, "commit") as commit,
		):
			store_compiled_specs_for_instances.execute()

		commit.assert_called()
		for run in runs:
			self.assertTrue(run.reload().compiled_spec)


def make_run(**values):
	run = frappe.get_doc({"doctype": RUN, "process_model": "Spec Test", "status": "Active", **values})
	run.flags.ignore_links = True
	return run.insert(ignore_permissions=True, ignore_mandatory=True)  # test fixture
