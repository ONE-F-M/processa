# Copyright (c) 2026, one-fm and contributors
"""The Testing Agent routing patch runs on a site that has none of the Testing Agent records."""

from __future__ import annotations

from unittest.mock import patch as mock_patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import testing_agent_routes_to_opus_only_when_hard as patch


class TestTestingAgentRoutesToOpusPatchOnAFreshSite(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_it_runs_when_the_agent_configurations_are_missing(self):
		with mock_patch.object(frappe.db, "exists", return_value=False), mock_patch.object(
			frappe.db, "get_value", return_value=None
		), mock_patch.object(frappe.db, "set_value") as set_value:
			patch.execute()

		set_value.assert_not_called()
