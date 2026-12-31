# Copyright (c) 2026, one-fm and contributors
"""ProsAlly matches a change to the step it names, or says in plain words which one it could not find."""

import re

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_explains_a_missed_change as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import with_edits
from processa.tests.library import import_script


def library():
	lib = import_script("ProsAlly: Lib IR")
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec((DATA / fix.FUNCTIONS).read_text(), lib.__dict__)
	source = (DATA / "prosally_lib_ir.py").read_text()
	apply = re.search(r"^def apply_operations_partial\(.*?(?=^def )", source, re.M | re.S)[0]
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(with_edits(apply, fix.APPLY_EDITS), lib.__dict__)
	return lib


def diagram():
	return {
		"nodes": [{"id": "Activity_1", "name": "Update Operational Dashboard", "type": "userTask"}],
		"flows": [],
		"lanes": [],
	}


class TestProsallyExplainsAMissedChange(FrappeTestCase):
	def test_a_step_given_by_its_name_is_used(self):
		operations = [{"op": "remove", "id": "update_operational_dashboard"}]

		edited, applied, skipped = library().apply_operations_partial(diagram(), operations)

		self.assertEqual((edited["nodes"], len(applied), skipped), ([], 1, []))

	def test_an_unknown_id_is_explained_without_showing_it(self):
		operations = [
			{"op": "rename", "id": "Activity_1", "name": "Update Dashboard"},
			{"op": "remove", "id": "flow_task_update_dashboard_end_4"},
		]

		_, applied, skipped = library().apply_operations_partial(diagram(), operations)

		self.assertEqual(len(applied), 1)
		self.assertIn('I did not remove "update dashboard"', skipped[0])
		self.assertIn('remove "Update Dashboard"', skipped[0])
		self.assertNotIn("flow_task", skipped[0])
