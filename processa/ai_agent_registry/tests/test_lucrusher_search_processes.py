import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_registry.definitions.lucrusher.tools import search_processes_for_lucrusher

PROBE = "ZZ LuCrusher Search Probe"


class TestLuCrusherSearchProcesses(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for title in (PROBE, PROBE + " Two"):
			frappe.get_doc(
				{
					"doctype": "Process",
					"process_name": title,
					"description": "Test process for the LuCrusher search.",
					"process_owner": "Administrator",
				}
			).insert()

	def test_exact_match_is_returned_once(self):
		result = search_processes_for_lucrusher(PROBE)
		self.assertEqual(result["exact_match"]["name"], PROBE)
		self.assertEqual(result["exact_match"]["process_owner"], "Administrator")
		self.assertNotIn(PROBE, [row["name"] for row in result["partial_matches"]])
		self.assertEqual(result["total"], 1 + len(result["partial_matches"]))

	def test_partial_match_without_exact_match(self):
		result = search_processes_for_lucrusher("LuCrusher Search Probe")
		self.assertIsNone(result["exact_match"])
		self.assertEqual(
			{row["name"] for row in result["partial_matches"]} & {PROBE, PROBE + " Two"},
			{PROBE, PROBE + " Two"},
		)
		self.assertEqual(result["total"], len(result["partial_matches"]))

	def test_blank_term_returns_nothing(self):
		for term in ("", "   "):
			self.assertEqual(
				search_processes_for_lucrusher(term), {"exact_match": None, "partial_matches": [], "total": 0}
			)

	def test_user_without_process_read_is_refused(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"lucrusher.search.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "No Process Read",
				"send_welcome_email": 0,
			}
		).insert()
		with self.set_user(user.name), self.assertRaises(frappe.PermissionError):
			search_processes_for_lucrusher(PROBE)
