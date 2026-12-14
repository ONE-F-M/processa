# Copyright (c) 2026, one-fm and contributors
# Inline engine execution.
#
# Engine passes triggered by a doc event or a user action run inline in the
# request. Background work is the AI-only job produced by the park-and-enqueue
# seam (see test_ai_park_enqueue) and the start of a document that a run
# without a context document creates inside a job
# (see test_scheduler_run_queues_document_starts).

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

test_ignore = ["BPMN Process Model"]


class TestInlineEngineWiring(FrappeTestCase):
	"""Both engine entry points run inline with no whole-pass enqueue
	(source-level checks, same style as test_ai_agent_queue)."""

	def _source(self, module) -> str:
		return open(module.__file__.replace(".pyc", ".py")).read()

	def _func_body(self, module, func_def: str) -> str:
		source = self._source(module)
		body = source[source.index(func_def) :]
		return body[: body.index("\ndef ")]

	def test_trigger_start_runs_inline(self):
		from processa.processa_engine import triggers

		body = self._func_body(triggers, "def _maybe_start_instance")
		# The first engine pass runs inline in the save request…
		self.assertIn("start_queued_instance(instance.name", body)
		# …and the one queued start is for documents a run without a context document creates inside a job.
		self.assertEqual(body.count("frappe.enqueue"), 1)
		gate = body.index("if frappe.flags.bpmn_queue_document_starts:")
		self.assertLess(gate, body.index("frappe.enqueue"))
		self.assertLess(body.index("frappe.enqueue"), body.index("else:", gate))
		self.assertLess(body.index("else:", gate), body.index("start_queued_instance(instance.name"))

	def test_complete_task_runs_inline(self):
		from processa.processa_engine.instances import task_actions

		body = self._func_body(task_actions, "def complete_task")
		self.assertIn("_complete_task_job(", body)
		self.assertNotIn("frappe.enqueue", body)
		# The response reports the real resulting state.
		self.assertIn('"queued": False', body)
		self.assertIn('"waiting_for_ai"', body)

	def test_no_in_test_branch_at_entry_points(self):
		# Inline is unconditional — no environment-dependent branching left.
		from processa.processa_engine.instances import task_actions
		from processa.processa_engine import triggers

		for module, func in (
			(triggers, "def _maybe_start_instance"),
			(task_actions, "def complete_task"),
		):
			body = self._func_body(module, func)
			self.assertNotIn(
				"frappe.flags.in_test",
				body,
				f"{func} still branches on in_test",
			)

	def test_doc_event_advance_still_inline(self):
		from processa.processa_engine import triggers

		body = self._func_body(triggers, "def _advance_instance_on_doc_event")
		self.assertNotIn("frappe.enqueue", body)
		self.assertIn("instance.advance(", body)

	def test_trigger_has_no_queue_call_sites_left(self):
		# Now the seam (bpmn_process_instance.py) and the explicit
		# start_process_async API are the only bpmn_ai_agent producers.
		from processa.processa_engine import triggers

		self.assertNotIn('queue="bpmn_ai_agent"', self._source(triggers))

	def test_start_queued_instance_guard_survives(self):
		# Stranded pre-inline Queued instances must still be startable.
		from processa.processa_engine import triggers

		body = self._func_body(triggers, "def start_queued_instance")
		self.assertIn('if instance.status != "Queued":', body)
