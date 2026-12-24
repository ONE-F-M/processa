# Copyright (c) 2026, one-fm and contributors
"""Runs with no old map: only records the new map's start event would start are moved, and replayed
steps run as Administrator whoever runs the migration."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.processa_legacy_migration import (
	legacy_migration,
)
from processa.processa_engine.doctype.processa_legacy_migration import (
	test_legacy_migration_edge_cases as edge,
)
from processa.processa_engine.doctype.processa_legacy_migration.test_processa_legacy_migration import (
	APPROVED,
	DONE,
	DRAFT,
	DT,
	OLD,
	deploy,
	migration,
	run_start,
	straight_xml,
)

NOBODY = "_plm_start_nobody@example.com"
ANALYST = "_plm_start_analyst@example.com"


class TestLegacyMigrationStartCondition(FrappeTestCase):
	_plm = staticmethod(edge.TestLegacyMigrationEdgeCases._plm)
	_unstarted = edge.TestLegacyMigrationEdgeCases._unstarted
	_instance_of = edge.TestLegacyMigrationEdgeCases._instance_of
	_run_on = edge.TestLegacyMigrationEdgeCases._run_on
	_waits_of = edge.TestLegacyMigrationEdgeCases._waits_of
	_returning_map = edge.TestLegacyMigrationEdgeCases._returning_map
	_ungated_map = edge.TestLegacyMigrationEdgeCases._ungated_map

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for state in (DRAFT, APPROVED, DONE):
			if not frappe.db.exists("Workflow State", state):
				frappe.get_doc(
					{"doctype": "Workflow State", "workflow_state_name": state, "style": "Primary"}
				).insert()
		for email, role in ((NOBODY, "Blogger"), (ANALYST, "Business Analyst")):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "plm",
					"send_welcome_email": 0,
					"roles": [{"role": role}],
				}
			).insert()

	def setUp(self):
		super().setUp()
		trigger = patch("processa.processa_engine.triggers.on_doc_event")
		trigger.start()
		self.addCleanup(trigger.stop)
		frappe.db.savepoint("plm_start_test")
		self.addCleanup(frappe.db.rollback, save_point="plm_start_test")

	@staticmethod
	def _owned_by_administrator_xml(pid):
		"""A map whose start event only starts a record that Administrator owns."""
		plain = '<bpmn:startEvent id="Start_1" name="Start"><bpmn:outgoing>Flow_0</bpmn:outgoing></bpmn:startEvent>'
		conditional = (
			'<bpmn:startEvent id="Start_1" name="Start"><bpmn:outgoing>Flow_0</bpmn:outgoing>'
			f'<bpmn:conditionalEventDefinition spiffworkflow:triggerDoctype="{DT}" '
			'spiffworkflow:triggerType="After Insert" spiffworkflow:triggerFieldName="owner" '
			'spiffworkflow:triggerFieldValue="Administrator">'
			"<bpmn:condition>docstatus == 0</bpmn:condition>"
			"</bpmn:conditionalEventDefinition></bpmn:startEvent>"
		)
		return straight_xml(pid, OLD).replace(plain, conditional)

	def test_with_no_old_map_a_record_the_start_event_would_not_start_is_not_counted_or_moved(self):
		new_map = deploy("PLM Start Conditional", self._owned_by_administrator_xml)
		starts, left_out = self._unstarted(APPROVED), self._unstarted(APPROVED)
		frappe.db.set_value(DT, left_out, "owner", NOBODY)
		mapping = [(APPROVED, APPROVED)]
		draft = frappe.get_doc(
			"Processa Legacy Migration", migration(None, new_map, mapping, status="Queued")
		)
		legacy_migration._count_unstarted(draft)
		self.assertEqual([d.record_count for d in draft.state_map], [1])
		frappe.delete_doc("Processa Legacy Migration", draft.name, force=True)

		plm = self._run_on(new_map, mapping)
		self.assertEqual((plm.total_records, plm.migrated_count, plm.status), (1, 1, "Completed"))
		self.assertEqual(plm.error_logs, [])
		self.assertTrue(self._instance_of(starts))
		self.assertIsNone(self._instance_of(left_out))

	@staticmethod
	def _draft_only_xml(pid):
		"""A map whose start event has a start condition and no field filter."""
		plain = '<bpmn:startEvent id="Start_1" name="Start"><bpmn:outgoing>Flow_0</bpmn:outgoing></bpmn:startEvent>'
		conditional = (
			'<bpmn:startEvent id="Start_1" name="Start"><bpmn:outgoing>Flow_0</bpmn:outgoing>'
			f'<bpmn:conditionalEventDefinition spiffworkflow:triggerDoctype="{DT}" '
			'spiffworkflow:triggerType="After Insert">'
			"<bpmn:condition>docstatus == 0</bpmn:condition>"
			"</bpmn:conditionalEventDefinition></bpmn:startEvent>"
		)
		return straight_xml(pid, OLD).replace(plain, conditional)

	def test_with_no_old_map_a_start_condition_alone_limits_the_record_count(self):
		new_map = deploy("PLM Start Draft Only", self._draft_only_xml)
		self._unstarted(APPROVED)
		submitted = self._unstarted(APPROVED)
		frappe.db.set_value(DT, submitted, "docstatus", 1)
		draft = frappe.get_doc(
			"Processa Legacy Migration",
			migration(None, new_map, [(APPROVED, APPROVED)], status="Queued"),
		)
		legacy_migration._count_unstarted(draft)
		self.assertEqual([d.record_count for d in draft.state_map], [1])

	def test_a_replayed_script_runs_as_administrator_when_a_business_analyst_runs_the_migration(self):
		script = (
			'if "Purchase Manager" not in frappe.get_roles(frappe.session.user):\n'
			'    frappe.throw("Only a Purchase Manager may take this action")\n'
			"step_valid = True"
		)
		new_map = self._ungated_map("PLM Start Role Check", script)
		record = self._unstarted(edge.PENDING)
		name = migration(None, new_map, [(edge.PENDING, edge.PENDING)], status="Queued")
		with self.set_user(ANALYST):
			_jobs, errors = run_start(name)
		plm = self._plm(name)
		self.assertEqual(errors, [])
		self.assertEqual((plm.total_records, plm.migrated_count, plm.status), (1, 1, "Completed"))
		self.assertEqual(plm.error_logs, [])
		self.assertEqual(self._waits_of(record), {"Task_wait"})
