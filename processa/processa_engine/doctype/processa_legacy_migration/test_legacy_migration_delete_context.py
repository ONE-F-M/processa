# Copyright (c) 2026, one-fm and contributors
"""A record named in a migration's Error Logs can be deleted; its rows stay behind as text."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.bpmn_process_instance.bpmn_process_instance import BPMNProcessInstance
from processa.processa_engine.doctype.processa_legacy_migration.legacy_migration_move import log_error_row

CONTEXT_DT = "Workflow State"
MODEL = "_Test PLM Delete Context Map"
MAPPED_STATE = "_Test PLM Delete Mapped"


def _model():
	if frappe.db.exists("BPMN Process Model", MODEL):
		return
	doc = frappe.get_doc(
		{"doctype": "BPMN Process Model", "title": MODEL, "process_id": "p", "version": 1, "bpmn_xml": "<x/>"}
	)
	doc.name = MODEL
	doc.db_insert()


def _state(name):
	if not frappe.db.exists("Workflow State", name):
		frappe.get_doc(
			{"doctype": "Workflow State", "workflow_state_name": name, "style": "Primary"}
		).insert()
	return name


def _migration(old_state=MAPPED_STATE):
	"""A Completed migration, written without hooks the way a finished run leaves it."""
	plm = frappe.get_doc(
		{
			"doctype": "Processa Legacy Migration",
			"from_model": MODEL,
			"to_model": MODEL,
			"target_doctype": CONTEXT_DT,
			"status": "Completed",
			"total_records": 5,
			"migrated_count": 3,
			"failed_count": 2,
			"state_map": [{"old_state": old_state, "new_state": MAPPED_STATE}],
		}
	)
	plm.set_new_name()
	plm.db_insert()
	plm.state_map[0].parent = plm.name
	plm.state_map[0].db_insert()
	return plm.name


def _instance(context_name, status):
	inst = frappe.get_doc(
		{
			"doctype": "BPMN Process Instance",
			"process_model": MODEL,
			"status": status,
			"context_doctype": CONTEXT_DT,
			"context_docname": context_name,
		}
	)
	inst.db_insert()
	return inst.name


def _log(plm_name, context_name, instance=None, idx=1):
	old = frappe._dict(context_doctype=CONTEXT_DT, context_docname=context_name, name=instance)
	log_error_row(plm_name, old, "Replay stuck", "", idx)


def _row(plm_name):
	return frappe.db.get_value(
		"Legacy Migration Error Log",
		{"parent": plm_name},
		["document_doctype", "document_name", "deleted_document", "old_instance", "deleted_old_instance"],
		as_dict=True,
	)


class TestDeletingARecordInAMigrationLog(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_model()
		_state(MAPPED_STATE)

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("plm_delete_context")
		self.addCleanup(frappe.db.rollback, save_point="plm_delete_context")
		self.record = _state("_Test PLM Delete Record")
		self.plm = _migration()

	def test_a_row_with_no_old_instance_lets_the_delete_through_and_keeps_the_row_as_text(self):
		_log(self.plm, self.record)
		before = frappe.db.get_value(
			"Processa Legacy Migration",
			self.plm,
			["modified", "status", "total_records", "migrated_count", "failed_count"],
			as_dict=True,
		)

		frappe.delete_doc(CONTEXT_DT, self.record)

		self.assertFalse(frappe.db.exists(CONTEXT_DT, self.record))
		row = _row(self.plm)
		self.assertEqual((row.document_doctype, row.document_name), (CONTEXT_DT, None))
		self.assertEqual(row.deleted_document, self.record)
		after = frappe.db.get_value(
			"Processa Legacy Migration",
			self.plm,
			["modified", "status", "total_records", "migrated_count", "failed_count"],
			as_dict=True,
		)
		self.assertEqual(after, before)

	def test_an_old_instance_deleted_with_the_record_moves_to_deleted_old_instance(self):
		inst = _instance(self.record, "Completed")
		_log(self.plm, self.record, inst)
		delete_doc = frappe.delete_doc

		with patch.object(frappe, "delete_doc", wraps=delete_doc) as spy:
			delete_doc(CONTEXT_DT, self.record)

		self.assertFalse(frappe.db.exists("BPMN Process Instance", inst))
		forced = [c for c in spy.call_args_list if c.kwargs.get("force")]
		self.assertEqual(forced, [], "the instance should delete without the force fallback")
		row = _row(self.plm)
		self.assertEqual((row.old_instance, row.deleted_old_instance), (None, inst))
		self.assertEqual(row.deleted_document, self.record)

	def test_a_kept_instance_keeps_its_old_instance_link(self):
		inst = _instance(self.record, "Active")
		_log(self.plm, self.record, inst)

		# The instance takes the Delete message, so the hook cancels and keeps it.
		with patch.object(BPMNProcessInstance, "receive_message", return_value=None):
			frappe.delete_doc(CONTEXT_DT, self.record)

		self.assertTrue(frappe.db.exists("BPMN Process Instance", inst))
		row = _row(self.plm)
		self.assertEqual((row.old_instance, row.deleted_old_instance), (inst, None))
		self.assertEqual(row.deleted_document, self.record)

	def test_the_migration_still_saves_in_full_after_the_delete(self):
		_log(self.plm, self.record, _instance(self.record, "Completed"))
		frappe.delete_doc(CONTEXT_DT, self.record)
		frappe.db.set_value("Processa Legacy Migration", self.plm, "status", "Failed", update_modified=False)

		# The migration's own map saves it this way to move its workflow state.
		with patch.dict(frappe.flags, {"bpmn_engine_action": True}):
			frappe.get_doc("Processa Legacy Migration", self.plm).save()

	def test_another_real_link_still_blocks_the_delete_and_leaves_the_row_alone(self):
		_log(self.plm, self.record)
		_migration(old_state=self.record)  # its state map links the record for real

		frappe.db.savepoint("blocked_delete")
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc(CONTEXT_DT, self.record)
		frappe.db.rollback(save_point="blocked_delete")

		self.assertTrue(frappe.db.exists(CONTEXT_DT, self.record))
		row = _row(self.plm)
		self.assertEqual((row.document_name, row.deleted_document), (self.record, None))

	def test_every_migration_that_logged_the_record_is_updated(self):
		second = _migration()
		_log(self.plm, self.record)
		_log(second, self.record)

		frappe.delete_doc(CONTEXT_DT, self.record)

		for plm in (self.plm, second):
			row = _row(plm)
			self.assertEqual((row.document_name, row.deleted_document), (None, self.record))
