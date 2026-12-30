# Copyright (c) 2026, one-fm and contributors
"""Every script on this site's active Docu map passes the approval check that runs before it."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.code_checks.script_gate import collect_script_security_violations


class TestDocuToolScriptsAreNotBlocked(FrappeTestCase):
	def test_no_script_on_an_active_docu_map_is_blocked(self):
		maps = frappe.get_all(
			"BPMN Process Model",
			filters={"is_active": 1, "name": ["like", "Docu%"]},
			fields=["name", "bpmn_xml", "process_name"],
		)
		if not maps:
			# A fresh install seeds no Docu map, so there is nothing to check.
			self.skipTest("This site has no Docu map")

		blocked = [
			f"{model.name}: {found['server_script']} needs {found['name']}"
			for model in maps
			for found in collect_script_security_violations(model.bpmn_xml, model.process_name)
		]

		self.assertEqual(blocked, [])
