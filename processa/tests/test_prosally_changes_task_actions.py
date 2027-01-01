# Copyright (c) 2026, one-fm and contributors
"""ProsAlly writes a user task's new action buttons into the map."""

import json
from xml.etree import ElementTree as ET

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_changes_task_actions as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.tests.library import import_script

SPIFF = "{http://spiffworkflow.org/bpmn/schema/1.0/core}"

MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"><bpmn:process id="p">'
	'<bpmn:userTask id="review" spiffworkflow:assigneeUser="a@example.com" '
	'spiffworkflow:taskActions="[{&#34;action&#34;:&#34;Approve&#34;,&#34;confirmTransition&#34;:&#34;true&#34;},'
	'{&#34;action&#34;:&#34;Reject&#34;}]"/></bpmn:process></bpmn:definitions>'
)


class TestProsallyChangesTaskActions(FrappeTestCase):
	def test_new_buttons_replace_the_old_ones_and_keep_their_flags(self):
		lib = import_script("ProsAlly: Lib Map XML")
		source = (DATA / fix.FUNCTIONS).read_text()
		exec(source, lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		operation = {"op": "set_actions", "id": "review", "actions": ["Approve Absence", "Reject Absence"]}

		written = ET.fromstring(lib.apply_task_actions(MAP, [operation]))

		task = next(e for e in written.iter() if e.get("id") == "review")
		self.assertEqual(
			json.loads(task.get(SPIFF + "taskActions")),
			[{"action": "Approve Absence", "confirmTransition": "true"}, {"action": "Reject Absence"}],
		)
		self.assertEqual(task.get(SPIFF + "assigneeUser"), "a@example.com")

	def test_an_added_button_keeps_the_others_and_the_current_ones_are_listed(self):
		lib = import_script("ProsAlly: Lib Map XML")
		source = (DATA / fix.FUNCTIONS).read_text()
		exec(source, lib.__dict__)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		operation = {"op": "set_actions", "id": "review", "actions": ["Escalate", "Approve", "Reject"]}

		written = ET.fromstring(lib.apply_task_actions(MAP, [operation]))

		task = next(e for e in written.iter() if e.get("id") == "review")
		self.assertEqual(
			json.loads(task.get(SPIFF + "taskActions")),
			[
				{"action": "Escalate"},
				{"action": "Approve", "confirmTransition": "true"},
				{"action": "Reject"},
			],
		)
		self.assertIn('"review": ["Approve", "Reject"]', lib.task_actions_note(MAP))

	def test_only_a_user_task_takes_buttons(self):
		lib = import_script("ProsAlly: Lib IR")
		exec(
			fix.IR_HANDLER, lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		ir = {"nodes": [{"id": "send", "type": "serviceTask"}, {"id": "review", "type": "userTask"}]}

		self.assertIn("only a user task", lib._set_actions(ir, {"id": "send", "actions": ["Go"]}))
		self.assertIn("no action names", lib._set_actions(ir, {"id": "review", "actions": []}))
		self.assertEqual(lib._set_actions(ir, {"id": "review", "actions": ["Go"]}), "")
