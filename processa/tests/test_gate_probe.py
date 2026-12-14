from frappe.tests.utils import FrappeTestCase

from processa.gate_probe import days_in_month


class TestGateProbe(FrappeTestCase):
	def test_february_non_leap_year_has_28_days(self):
		self.assertEqual(days_in_month(2026, 2), 28)

	def test_february_leap_year_has_29_days(self):
		self.assertEqual(days_in_month(2028, 2), 29)

	def test_month_above_12_raises_value_error(self):
		with self.assertRaises(ValueError):
			days_in_month(2026, 13)

	def test_gate_stays_red(self):
		self.assertEqual(1, 2)
