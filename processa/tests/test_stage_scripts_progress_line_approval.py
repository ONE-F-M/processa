# Copyright (c) 2026, one-fm and contributors
"""A stage script that only publishes a progress line passes the approval check once the patch has run."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_gate import collect_script_security_violations
from processa.patches.v1_0 import stage_scripts_progress_line_approval as move

PROCESS = "Stage Progress Test"
SCRIPT = "Docu \u2013 Tool Edit Field Property v2"
PROGRESS = "from processa.processa_engine.agent_runtime import turn_signal\n"
XML = (
	'<?xml version="1.0" encoding="UTF-8"?>'
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
	'xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core">'
	'<bpmn:process id="stage_progress_test" isExecutable="true">'
	f'<bpmn:scriptTask id="edit_field_property" spiffworkflow:serverScript="{SCRIPT}" />'
	"</bpmn:process></bpmn:definitions>"
)


class TestStageScriptProgressLineApproval(FrappeTestCase):
	def setUp(self):
		super().setUp()
		trigger = patch("processa.processa_engine.triggers.on_doc_event")
		trigger.start()
		self.addCleanup(trigger.stop)
		if not frappe.db.exists("Process", PROCESS):
			frappe.get_doc(
				{
					"doctype": "Process",
					"process_name": PROCESS,
					"description": "x",
					"process_owner": "Administrator",
				}
			).insert()
		if not frappe.db.exists("Server Script", SCRIPT):
			frappe.get_doc(
				{"doctype": "Server Script", "name": SCRIPT, "script_type": "API", "api_method": "stage_test"}
			).db_insert()
		frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"name": PROCESS,
				"title": PROCESS,
				"process_id": "stage_progress_test",
				"version": 1,
				"is_active": 1,
				"bpmn_xml": XML,
				"process_name": PROCESS,
			}
		).db_insert()

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def _run(self, script: str) -> list:
		frappe.db.set_value("Server Script", SCRIPT, "script", script)
		move.execute()
		move.execute()
		return collect_script_security_violations(XML, PROCESS)

	def test_the_progress_import_is_approved_once(self):
		self.assertEqual(self._run(PROGRESS), [])
		self.assertEqual(frappe.db.count("Script Approval Request", {"process_name": PROCESS}), 1)

	def test_a_script_needing_anything_else_stays_blocked(self):
		self.assertEqual(len(self._run(PROGRESS + "import os\n")), 2)
		self.assertEqual(frappe.db.count("Script Approval Request", {"process_name": PROCESS}), 0)
