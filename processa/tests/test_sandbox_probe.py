# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt

from frappe.tests.utils import FrappeTestCase

from processa.api.sandbox_probe import probe_info


class TestSandboxProbe(FrappeTestCase):
	def test_probe_info_reports_the_app_and_ok(self):
		out = probe_info()
		self.assertEqual(out["app"], "processa")
		self.assertIs(out["ok"], True)
