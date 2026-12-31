# Copyright (c) 2026, one-fm and contributors
"""A script request for one named step is handed to Logix, or answered with why it was not."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_script_step_library_refresh as refresh_patch
from processa.patches.v1_0 import prosally_sends_a_script_step_to_logix as patch_module
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script
from processa.tests.test_prosally_step_context import LIBRARY, make_fixture_model

REQUEST = "Write the script for {0}. Reject a visit with no site."
LINKED_SCRIPT = "Fixture Total Script"
CLASSIFIER = """if True:
    known = intent in frozenset({"DIAGNOSE"})
    if large:
        result["next"] = "proposal"
    elif intent == "DIAGNOSE":
        result["next"] = "diagnose"
"""


class TestScriptStepOutput(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.model = make_fixture_model().name
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": LINKED_SCRIPT,
				"script_type": "API",
				"api_method": "fixture_total_script",
				"script": "total = 1 + 1",
			}
		).insert()

	def test_a_script_task_named_in_any_case_is_handed_to_logix_with_the_request_and_its_context(self):
		output, calls = self.ask("add UP")
		conversation, agent, step, brief, files, _sender = calls[0]
		self.assertEqual((conversation, agent, files), ("CONV-1", "logix_agent", None))
		self.assertEqual((step["element_id"], step["current_script"]), ("Task_total", LINKED_SCRIPT))
		self.assertTrue(brief.startswith(REQUEST.format("add UP")))
		self.assertEqual(output["response"], "Sending Add up to Logix")
		self.assertEqual((output["intent"], output["action_intent"]), ("CLARIFY", "SCRIPT_FOR_STEP"))

	def test_a_misspelled_step_lists_the_closest_names_and_hands_nothing_over(self):
		output, calls = self.ask("Ad upp")
		self.assertEqual(calls, [])
		self.assertIn("- Add up", output["response"])
		self.assertIn("Which step do you mean?", output["response"])
		self.assertEqual(output["options"], [REQUEST.format("Add up")])

	def test_a_step_that_is_not_a_script_task_is_named_with_its_type(self):
		output, calls = self.ask("Log visit")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Log visit is a UserTask and cannot hold a script.")

	def test_an_unsaved_map_is_asked_to_be_saved(self):
		output, calls = self.ask("Add up", model="")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Save the map first. Then I can send Add up to Logix.")

	def test_a_step_typed_in_another_case_is_swapped_in_the_option_and_a_step_not_typed_is_named(self):
		output, _calls = self.ask("Ad upp", message=REQUEST.format("ad UPP"))
		self.assertEqual(output["options"], [REQUEST.format("Add up")])
		output, _calls = self.ask("Ad upp", message="Script that step")
		self.assertEqual(output["options"], ["Write the script for Add up"])

	def test_a_request_that_names_no_step_is_asked_which_step(self):
		output, calls = self.ask("")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Which step do you want the script for?")

	def test_the_brief_is_the_request_alone_when_the_person_can_read_the_linked_script(self):
		_output, calls = self.ask("Add up")
		self.assertEqual(calls[0][3], REQUEST.format("Add up"))

	def test_a_script_the_person_cannot_read_stops_the_hand_over(self):
		frappe.flags.requesting_user = "Guest"
		self.addCleanup(frappe.flags.pop, "requesting_user", None)
		output, calls = self.ask("Add up")
		self.assertEqual(calls, [])
		self.assertIn("You cannot read the script Fixture Total Script", output["response"])

	def test_a_refused_delegation_is_the_reply(self):
		def refuse(*args):
			frappe.throw("Logix is not live.")

		with patch("processa.a2a.step_jobs.delegate_step", refuse):
			output = import_script(LIBRARY).script_step_output("CONV-1", self.model, "x", "Add up")
		self.assertEqual(output["response"], "Logix is not live.")

	def ask(self, step: str, model: str | None = None, message: str | None = None):
		"""The reply for a request naming step, and the delegate_step calls it made."""
		calls = []
		with patch("processa.a2a.step_jobs.delegate_step", lambda *args: calls.append(args)):
			output = import_script(LIBRARY).script_step_output(
				"CONV-1", self.model if model is None else model, message or REQUEST.format(step), step
			)
		return output, calls


class TestClassifierEdit(FrappeTestCase):
	def test_a_script_request_is_allowed_and_answered_by_the_library(self):
		namespace, asked = self.route("SCRIPT_FOR_STEP")
		self.assertTrue(namespace["known"])
		self.assertEqual(namespace["result"]["next"], "finalize")
		self.assertEqual(asked, [("CONV-1", "My Map", "Write the script for Add up", "Add up")])

	def test_a_question_about_a_failing_step_is_still_diagnosed(self):
		namespace, asked = self.route("DIAGNOSE")
		self.assertEqual(namespace["result"]["next"], "diagnose")
		self.assertEqual(asked, [])

	def test_a_second_run_of_the_patch_changes_nothing(self):
		if not frappe.db.exists("Server Script", patch_module.CLASSIFY):
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": patch_module.CLASSIFY,
					"script_type": "API",
					"script": CLASSIFIER,
				}
			).insert()
		patch_module.execute()
		once = frappe.db.get_value("Server Script", patch_module.CLASSIFY, "script")
		patch_module.execute()
		self.assertEqual(frappe.db.get_value("Server Script", patch_module.CLASSIFY, "script"), once)
		self.assertEqual(once.count('elif intent == "SCRIPT_FOR_STEP":'), 1)
		self.assertEqual(once.count('elif intent == "DIAGNOSE":'), 1)

	def test_the_refresh_patch_brings_the_site_library_up_to_date(self):
		refresh_patch.execute()
		frappe.db.set_value("Server Script", LIBRARY, "script", "stale = 1")
		refresh_patch.execute()
		self.assertIn("_request_for", frappe.db.get_value("Server Script", LIBRARY, "script"))

	def route(self, intent: str):
		"""Where the edited classifier sends intent, and the library call it made."""
		asked = []

		def script_step_output(*args):
			asked.append(args)
			return {"response": "sent"}

		namespace = {
			"intent": intent,
			"large": False,
			"result": {},
			"context_docname": "CONV-1",
			"turn": {"diagram_name": "My Map"},
			"message": "Write the script for Add up",
			"data": {"step": "Add up"},
			"update_turn": lambda *args, **kwargs: None,
			"import_script": lambda name: SimpleNamespace(script_step_output=script_step_output),
		}
		edited = with_edits(CLASSIFIER, (patch_module.ALLOWED, patch_module.BRANCH))
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(edited, namespace)
		return namespace, asked
