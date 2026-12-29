import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0.process_owners_manage_their_own_agents import execute

DOCTYPE = "AI Agent Configuration"
OWNER = "agent_owner@example.com"
OTHER_ROLE = "Accounts Manager"


class TestProcessOwnerAgentAccess(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		execute()
		if not frappe.db.exists("User", OWNER):
			user = frappe.get_doc({"doctype": "User", "email": OWNER, "first_name": "Agent", "send_welcome_email": 0})
			user.insert(ignore_permissions=True)
			user.add_roles("Process Owner")

	def make_agent(self, label: str, **values):
		name = f"_Test {label} {frappe.generate_hash(length=6)}"
		doc = frappe.get_doc({
			"doctype": DOCTYPE, "agent_name": name, "agent_id": frappe.scrub(name),
			"agent_type": "Background", "agent_framework": "Direct API", **values,
		})
		doc.flags.ignore_mandatory = True
		return doc.insert()

	def test_owner_creates_and_edits_own_agent(self):
		with self.set_user(OWNER):
			doc = self.make_agent("own")
			doc.description = "changed"
			doc.save()
			self.assertFalse(doc.has_permission("delete"))

	def test_owner_reads_but_cannot_edit_another_agent(self):
		other = self.make_agent("admin")
		with self.set_user(OWNER):
			doc = frappe.get_doc(DOCTYPE, other.name)
			self.assertTrue(doc.has_permission("read"))
			doc.description = "changed"
			self.assertRaises(frappe.PermissionError, doc.save)

	def test_owner_cannot_give_an_agent_a_role_they_lack(self):
		with self.set_user(OWNER):
			self.assertRaises(
				frappe.PermissionError, self.make_agent, "role", agent_roles=[{"role": OTHER_ROLE}]
			)

	def test_owner_cannot_edit_own_agent_holding_a_role_they_lack(self):
		with self.set_user(OWNER):
			name = self.make_agent("granted").name
		admin_copy = frappe.get_doc(DOCTYPE, name)
		admin_copy.append("agent_roles", {"role": OTHER_ROLE})
		admin_copy.save()
		with self.set_user(OWNER):
			doc = frappe.get_doc(DOCTYPE, name)
			doc.system_prompt = "do something else"
			self.assertRaises(frappe.PermissionError, doc.save)

	def test_owner_cannot_choose_the_user_an_agent_runs_as(self):
		with self.set_user(OWNER):
			self.assertRaises(frappe.PermissionError, self.make_agent, "user", agent_user="Administrator")

	def test_owner_cannot_take_the_agent_creation_grant(self):
		with self.set_user(OWNER):
			self.assertRaises(frappe.PermissionError, self.make_agent, "grant", can_create_agents=1)
