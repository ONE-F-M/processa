# Copyright (c) 2026, one-fm and contributors
"""A map script that saves the record being migrated, while a required field of that record is empty."""

from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.processa_legacy_migration import legacy_migration_move
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_move import (
	migrate_record,
	unstarted_record,
)
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_replay import (
	build_context,
	fast_forward,
)
from processa.processa_engine.doctype.processa_legacy_migration.test_processa_legacy_migration import (
	APPROVED,
	DRAFT,
	DT,
	OLD,
	deploy,
	migration,
)

MAPPING = [(DRAFT, DRAFT), (APPROVED, APPROVED)]


def _supplier_missing(doc):
	"""Reports supplier as a required field left empty, on GP Letter Request only."""
	return [("supplier", "Supplier is required")] if doc.doctype == DT else []


def _fast_forward_saving_the_record(ctx, old):
	"""Saves the record the way a map script does, then replays as usual."""
	frappe.get_doc(old.context_doctype, old.context_docname).save()
	return fast_forward(ctx, old)


class TestLegacyMigrationNestedSaves(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for state in (DRAFT, APPROVED):
			if not frappe.db.exists("Workflow State", state):
				frappe.get_doc(
					{"doctype": "Workflow State", "workflow_state_name": state, "style": "Primary"}
				).insert()
		cls.new_map = deploy("PLM Nested New", OLD)

	def setUp(self):
		super().setUp()
		trigger = patch("processa.processa_engine.triggers.on_doc_event")
		trigger.start()
		self.addCleanup(trigger.stop)
		frappe.db.savepoint("plm_nested_test")
		self.addCleanup(frappe.db.rollback, save_point="plm_nested_test")

	def _record_and_context(self):
		record = frappe.get_doc({"doctype": DT}).insert().name
		frappe.db.set_value(DT, record, "workflow_state", APPROVED)
		name = migration(None, self.new_map, MAPPING, status="Running")
		return record, name, build_context(frappe.get_doc("Processa Legacy Migration", name))

	def test_a_map_script_saving_the_record_being_moved_skips_the_required_field_check(self):
		record, name, ctx = self._record_and_context()
		with (
			patch.object(Document, "_get_missing_mandatory_fields", _supplier_missing),
			patch.object(legacy_migration_move, "fast_forward", _fast_forward_saving_the_record),
		):
			self.assertTrue(migrate_record(ctx, unstarted_record(DT, record), 1))
		self.assertEqual(frappe.get_doc("Processa Legacy Migration", name).error_logs, [])
		self.assertEqual(frappe.db.get_value(DT, record, ["workflow_state", "supplier"]), (APPROVED, None))

	def test_after_the_move_a_normal_save_of_the_record_still_refuses_an_empty_required_field(self):
		record, _name, ctx = self._record_and_context()
		with patch.object(Document, "_get_missing_mandatory_fields", _supplier_missing):
			self.assertTrue(migrate_record(ctx, unstarted_record(DT, record), 1))
			self.assertIsNone(frappe.flags.processa_migrating_record)
			with self.assertRaises(frappe.MandatoryError):
				frappe.get_doc(DT, record).save()

	def test_a_save_of_another_record_during_a_move_still_refuses_an_empty_required_field(self):
		record, _name, ctx = self._record_and_context()
		other = frappe.get_doc({"doctype": DT}).insert().name
		refused = []

		def save_the_other_record(ctx, old):
			try:
				frappe.get_doc(DT, other).save()
			except frappe.MandatoryError:
				refused.append(other)
			return fast_forward(ctx, old)

		with (
			patch.object(Document, "_get_missing_mandatory_fields", _supplier_missing),
			patch.object(legacy_migration_move, "fast_forward", save_the_other_record),
		):
			self.assertTrue(migrate_record(ctx, unstarted_record(DT, record), 1))
		self.assertEqual(refused, [other])
