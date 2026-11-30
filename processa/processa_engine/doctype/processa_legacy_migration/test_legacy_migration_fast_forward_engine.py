# Copyright (c) 2026, one-fm and contributors
"""The fast-forward engine knows the new map, so approvals for its script tasks are found."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.doctype.processa_legacy_migration import legacy_migration_replay as replay


class TestFastForwardEngine(FrappeTestCase):
	def test_the_engine_is_built_for_the_new_map(self):
		ctx = frappe._dict(plm=frappe._dict(to_model="PLM Fast Forward Map"), to_spec={})
		wf = MagicMock()
		with (
			patch.object(replay, "_mapped_state", return_value="Approved"),
			patch.object(replay, "_spec_workflow", return_value=wf),
			patch.object(replay, "_record_values", return_value={}),
			patch.object(replay, "_advance", side_effect=RuntimeError("stop after the engine is built")),
		):
			with self.assertRaises(RuntimeError):
				replay.fast_forward(ctx, frappe._dict(context_doctype="ToDo", context_docname="x"))
		self.assertEqual(getattr(wf.script_engine._instance, "process_model", None), "PLM Fast Forward Map")
