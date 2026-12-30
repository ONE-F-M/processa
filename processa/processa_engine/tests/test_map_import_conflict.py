# Copyright (c) 2026, one-fm and contributors
"""An import retries once on a write conflict, reports a second one, and cannot overlap a deploy or disable on the same map."""

from unittest.mock import patch

import frappe
from frappe.exceptions import QueryDeadlockError, TimestampMismatchError
from frappe.tests.utils import FrappeTestCase
from frappe.utils import cint

from processa.api import deploy
from processa.api.deploy import compile_process_model, disable_process_model
from processa.processa_engine.compiler import compile_step
from processa.processa_engine.compiler.map_lock import map_lock
from processa.processa_engine.maps.saving import import_model

DOCTYPE = "BPMN Process Model"
MODEL = "Map Import Conflict Test Model"
PROCESS_ID = "map_import_conflict"
LOCK_MESSAGE = "Another import, deploy or disable is running on this map"
TRACKED = ["diagram_revision", "serialized_spec", "deployed_at"]


def _xml(label: str) -> str:
	return f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
                  id="Defs_map_import_conflict" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="{PROCESS_ID}" name="{label}" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="e" />
    <bpmn:endEvent id="e"><bpmn:incoming>f1</bpmn:incoming></bpmn:endEvent>
  </bpmn:process>
</bpmn:definitions>"""


FIRST_XML = _xml("first")
SECOND_XML = _xml("second")


class TestMapImportConflict(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self._remove_model()
		doc = frappe.new_doc(DOCTYPE)
		doc.name = MODEL
		doc.title = MODEL
		doc.process_id = PROCESS_ID
		doc.bpmn_xml = FIRST_XML
		doc.version = 1
		doc.insert()
		# A real rollback inside the import would otherwise discard this fixture.
		frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit
		self.addCleanup(self._remove_model)

	def _remove_model(self):
		frappe.db.rollback()
		if frappe.db.exists(DOCTYPE, MODEL):
			frappe.delete_doc(DOCTYPE, MODEL, force=1)
		frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit

	def _stored(self) -> dict:
		return frappe.db.get_value(DOCTYPE, MODEL, [*TRACKED, "bpmn_xml"], as_dict=True)

	def _compile_failing_first(self, error_class, failures: int):
		"""A compile_by_name stand-in that raises the conflict for the first `failures` calls, then compiles."""
		real = deploy.compile_by_name
		calls = []

		def compile_by_name(model_name):
			calls.append(model_name)
			if len(calls) <= failures:
				raise error_class()
			return real(model_name)

		return calls, patch("processa.api.deploy.compile_by_name", side_effect=compile_by_name)

	def test_a_conflict_then_success_retries_and_compiles(self):
		for error_class in (QueryDeadlockError, TimestampMismatchError):
			with self.subTest(error_class=error_class.__name__):
				calls, stand_in = self._compile_failing_first(error_class, failures=1)

				with stand_in:
					result = import_model(SECOND_XML, title=MODEL)

				self.assertEqual(len(calls), 2)
				self.assertTrue(result["compiled"])
				self.assertIsNone(result["compile_error"])
				self.assertEqual(self._stored().bpmn_xml, SECOND_XML)
				frappe.db.rollback()

	def test_two_conflicts_raise_with_the_map_title_and_keep_the_revision(self):
		before = self._stored()
		calls, stand_in = self._compile_failing_first(QueryDeadlockError, failures=2)

		with stand_in, self.assertRaises(frappe.ValidationError) as raised:
			import_model(SECOND_XML, title=MODEL)

		self.assertEqual(len(calls), 2)
		self.assertIn(MODEL, str(raised.exception))
		self.assertEqual(self._stored(), before)

	def test_a_good_import_updates_revision_spec_and_deploy_time_in_one_transaction(self):
		before = self._stored()

		result = import_model(SECOND_XML, title=MODEL)

		after = self._stored()
		self.assertTrue(result["compiled"])
		self.assertGreater(cint(after.diagram_revision), cint(before.diagram_revision))
		self.assertTrue(after.serialized_spec)
		self.assertTrue(after.deployed_at)

		frappe.db.rollback()
		self.assertEqual(self._stored(), before)

	def test_an_import_is_refused_while_the_map_lock_is_held(self):
		before = self._stored()

		with map_lock(PROCESS_ID), self.assertRaises(frappe.ValidationError) as raised:
			import_model(SECOND_XML, title=MODEL)

		self.assertIn(LOCK_MESSAGE, str(raised.exception))
		self.assertEqual(self._stored(), before)

	def test_a_deploy_is_refused_while_the_map_lock_is_held(self):
		with map_lock(PROCESS_ID), self.assertRaises(frappe.ValidationError) as raised:
			compile_process_model(MODEL)

		self.assertIn(LOCK_MESSAGE, str(raised.exception))
		self.assertFalse(self._stored().serialized_spec)

	def test_a_disable_is_refused_while_the_map_lock_is_held(self):
		compile_process_model(MODEL)

		with map_lock(PROCESS_ID), self.assertRaises(frappe.ValidationError) as raised:
			disable_process_model(MODEL)

		self.assertIn(LOCK_MESSAGE, str(raised.exception))
		self.assertEqual(frappe.db.get_value(DOCTYPE, MODEL, "is_active"), 1)

	def test_a_compile_error_that_is_not_a_conflict_keeps_the_import(self):
		before = self._stored()

		with patch("processa.api.deploy.compile_by_name", side_effect=frappe.ValidationError("Bad <b>shape</b>")):
			result = import_model(SECOND_XML, title=MODEL)

		self.assertFalse(result["compiled"])
		self.assertEqual(result["compile_error"], "Bad shape")
		self.assertEqual(self._stored().bpmn_xml, SECOND_XML)
		self.assertGreater(cint(self._stored().diagram_revision), cint(before.diagram_revision))

	def test_a_conflict_while_recompiling_a_calling_map_is_not_swallowed(self):
		caller = frappe._dict(name=MODEL, process_id=PROCESS_ID)

		with (
			patch.object(compile_step.frappe, "get_all", return_value=[caller]),
			patch.object(compile_step, "compile_model", side_effect=QueryDeadlockError),
			self.assertRaises(QueryDeadlockError),
		):
			compile_step._recompile_callers_of("called_map", "Called Map")
