"""The Monday email counts last week's verdicts and warns first. Plain unittest: no site."""

import unittest
from datetime import date
from unittest import mock

from processa.agents_sandbox import scoreboard as sb


def rows(passed, failed, untested):
	return [{"pass": passed, "fail": failed, "could_not_test": untested}]


class TestWeeklySummary(unittest.TestCase):
	def test_more_than_one_in_four_untested_is_the_first_line(self):
		message = sb.weekly_summary(rows(2, 0, 1), "a", "b")
		self.assertTrue(message.startswith("More than 1 in 4 criteria were Could not test (1 of 3)."))

	def test_exactly_one_in_four_does_not_warn(self):
		message = sb.weekly_summary(rows(2, 1, 1), "a", "b")
		self.assertTrue(message.startswith("Testing Agent results, a to b<br>Pass: 2<br>Fail: 1<br>Could not test: 1"))

	def test_it_counts_the_previous_monday_to_sunday(self):
		with mock.patch.object(sb, "frappe") as frappe, mock.patch.object(sb, "_tasks_where", return_value=[]) as tasks:
			frappe.db.get_single_value.return_value = "team@example.com"
			frappe.utils.getdate.return_value = date(2026, 12, 28)
			frappe.utils.add_days.side_effect = lambda day, n: date.fromordinal(day.toordinal() + n)
			sb.send_weekly_summary()
		self.assertEqual(tasks.call_args.args[0], [["creation", ">=", date(2026, 12, 21)], ["creation", "<", date(2026, 12, 28)]])
		self.assertEqual(frappe.sendmail.call_args.kwargs["subject"], "Testing Agent results, 2026-12-21 to 2026-12-27")

	def test_no_recipients_sends_nothing(self):
		with mock.patch.object(sb, "frappe") as frappe:
			frappe.db.get_single_value.return_value = None
			sb.send_weekly_summary()
		frappe.sendmail.assert_not_called()
