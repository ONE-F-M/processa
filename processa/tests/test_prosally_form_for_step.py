# Copyright (c) 2026, one-fm and contributors
"""A form request for one named step is handed to Docu, or answered with why it was not."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_sends_a_form_step_to_docu as patch_module
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script
from processa.tests.test_prosally_step_context import LIBRARY, make_fixture_model

REQUEST = "Add a form for {0} with a site field"
DOCU = "Docu Fixture Configuration"
CLASSIFIER = """if True:
    known = intent in frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP"})
    if large:
        result["next"] = "proposal"
    elif intent == "SCRIPT_FOR_STEP":
        update_turn(
            context_docname,
            output=import_script("ProsAlly: Lib Step Context").script_step_output(context_docname, turn.get("diagram_name") or "", message, data.get("step") or ""),
            done=True,
        )
        result["next"] = "finalize"
    elif intent == "DIAGNOSE":
        result["next"] = "diagnose"
"""


def live_docu(**changes):
	return frappe._dict({"name": DOCU, "lifecycle_status": "Live", "needs_attention_reason": None, **changes})


class TestFormStepOutput(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.model = make_fixture_model().name

	def test_a_user_task_without_a_form_is_handed_to_docu_with_the_request_and_an_empty_doctype(self):
		output, calls = self.ask("Check result")
		conversation, agent, step, brief, files, _sender = calls[0]
		self.assertEqual((conversation, agent, files), ("CONV-1", "docu_agent", None))
		self.assertEqual((step["element_id"], step["doctype"]), ("UserTask_noform", ""))
		self.assertEqual(brief, REQUEST.format("Check result"))
		self.assertEqual(output["response"], "Sending Check result to Docu")
		self.assertEqual((output["intent"], output["action_intent"]), ("CLARIFY", "FORM_FOR_STEP"))

	def test_a_user_task_with_a_form_is_handed_over_with_the_forms_doctype(self):
		_output, calls = self.ask("log VISIT")
		self.assertEqual((len(calls), calls[0][2]["doctype"]), (1, "Site Visit"))

	def test_a_misspelled_step_lists_the_closest_names_and_hands_nothing_over(self):
		output, calls = self.ask("Log visitt")
		self.assertEqual(calls, [])
		self.assertIn("- Log visit", output["response"])
		self.assertIn("Which step do you mean?", output["response"])
		self.assertEqual(output["options"], [REQUEST.format("Log visit")])
		self.assertEqual(output["action_intent"], "FORM_FOR_STEP")

	def test_a_step_not_typed_in_the_request_is_named_in_the_option(self):
		output, _calls = self.ask("Log visitt", message="Make a form for that step")
		self.assertEqual(output["options"], ["Add a form for Log visit"])

	def test_a_step_that_is_not_a_user_task_is_named_with_its_type(self):
		output, calls = self.ask("Add up")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Add up is a ScriptTask and cannot hold a form.")

	def test_an_unsaved_map_is_asked_to_be_saved(self):
		output, calls = self.ask("Check result", model="")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Save the map first. Then I can send Check result to Docu.")

	def test_a_request_that_names_no_step_is_asked_which_step(self):
		output, calls = self.ask("")
		self.assertEqual(calls, [])
		self.assertEqual(output["response"], "Which step do you want the form for?")

	def test_a_person_without_an_allowed_role_is_told_the_roles_and_nothing_is_handed_over(self):
		frappe.flags.requesting_user = "Guest"
		self.addCleanup(frappe.flags.pop, "requesting_user", None)
		with (
			patch("processa.api.a2a.user_may_use_agent", return_value=False) as may_use,
			patch("processa.api.a2a.allowed_roles_for", return_value={"Site Manager", "Reviewer"}),
		):
			output, calls = self.ask("Check result")
		self.assertEqual(calls, [])
		may_use.assert_called_once_with(DOCU, "Guest")
		self.assertEqual(
			output["response"], "You need the Reviewer or Site Manager role to have forms drafted."
		)

	def test_docu_that_is_not_live_gives_its_reason_and_nothing_is_handed_over(self):
		docu = live_docu(lifecycle_status="Needs Attention", needs_attention_reason="its model is disabled")
		output, calls = self.ask("Check result", docu=docu)
		self.assertEqual(calls, [])
		self.assertEqual(
			output["response"], "Docu is not available: its model is disabled. Ask an administrator."
		)

	def test_docu_not_live_without_a_reason_gives_its_status(self):
		output, _calls = self.ask("Check result", docu=live_docu(lifecycle_status="Draft"))
		self.assertEqual(output["response"], "Docu is not available: Draft. Ask an administrator.")

	def test_a_site_without_docu_says_it_is_not_set_up(self):
		output, calls = self.ask("Check result", docu=False)
		self.assertEqual(calls, [])
		self.assertEqual(
			output["response"], "Docu is not available: it is not set up on this site. Ask an administrator."
		)

	def test_a_refused_delegation_is_the_reply(self):
		def refuse(*args):
			frappe.throw("Docu is busy.")

		with self.docu(live_docu()), patch("processa.a2a.step_jobs.delegate_step", refuse):
			output = import_script(LIBRARY).form_step_output("CONV-1", self.model, "x", "Check result")
		self.assertEqual(output["response"], "Docu is busy.")
		self.assertEqual(output["action_intent"], "FORM_FOR_STEP")

	def docu(self, config):
		real = frappe.db.get_value

		def get_value(doctype, filters=None, *args, **kwargs):
			if doctype == "AI Agent Configuration" and filters == {"agent_id": "docu_agent"}:
				return config or None
			return real(doctype, filters, *args, **kwargs)

		return patch("frappe.db.get_value", get_value)

	def ask(self, step: str, model: str | None = None, message: str | None = None, docu=None):
		"""The reply for a request naming step, and the delegate_step calls it made."""
		calls = []
		with (
			self.docu(live_docu() if docu is None else docu),
			patch("processa.a2a.step_jobs.delegate_step", lambda *args: calls.append(args)),
		):
			output = import_script(LIBRARY).form_step_output(
				"CONV-1", self.model if model is None else model, message or REQUEST.format(step), step
			)
		return output, calls


class TestClassifierEdit(FrappeTestCase):
	def test_a_form_request_is_allowed_and_answered_by_the_library(self):
		namespace, asked = self.route("FORM_FOR_STEP")
		self.assertTrue(namespace["known"])
		self.assertEqual(namespace["result"]["next"], "finalize")
		self.assertEqual(asked, [("form", "CONV-1", "My Map", "Add a form for Add up", "Add up")])

	def test_a_script_request_and_a_failing_step_are_routed_as_before(self):
		namespace, asked = self.route("SCRIPT_FOR_STEP")
		self.assertEqual(namespace["result"]["next"], "finalize")
		self.assertEqual(asked, [("script", "CONV-1", "My Map", "Add a form for Add up", "Add up")])
		namespace, asked = self.route("DIAGNOSE")
		self.assertEqual(namespace["result"]["next"], "diagnose")
		self.assertEqual(asked, [])

	def test_a_second_run_of_the_patch_changes_nothing(self):
		if frappe.db.exists("Server Script", patch_module.CLASSIFY):
			frappe.db.set_value("Server Script", patch_module.CLASSIFY, "script", CLASSIFIER)
		else:
			frappe.get_doc(
				{
					"doctype": "Server Script",
					"name": patch_module.CLASSIFY,
					"script_type": "API",
					"script": CLASSIFIER,
				}
			).insert()
		edits = (patch_module.ALLOWED, patch_module.BRANCH)
		patch_module.apply_edits("Server Script", patch_module.CLASSIFY, "script", edits, patch_module.MARKER)
		once = frappe.db.get_value("Server Script", patch_module.CLASSIFY, "script")
		patch_module.apply_edits("Server Script", patch_module.CLASSIFY, "script", edits, patch_module.MARKER)
		self.assertEqual(frappe.db.get_value("Server Script", patch_module.CLASSIFY, "script"), once)
		self.assertEqual(once.count('elif intent == "FORM_FOR_STEP":'), 1)
		self.assertEqual(once.count('elif intent == "SCRIPT_FOR_STEP":'), 1)
		self.assertEqual(once.count('elif intent == "DIAGNOSE":'), 1)

	def test_the_eval_case_is_added_once_with_the_form_request_and_its_two_matches(self):
		with (
			patch("frappe.db.get_value", return_value="SUITE-1"),
			patch("frappe.db.exists", return_value=False),
			patch("frappe.get_doc") as get_doc,
		):
			patch_module.add_eval_case("AGENT-1", "MODEL-1")
		case = get_doc.call_args.args[0]
		self.assertEqual(case["title"], patch_module.CASE_TITLE)
		self.assertEqual(
			case["input_user_prompt"],
			"Add a form for Apply for Leave with employee, from date, to date and reason",
		)
		regexes = [a["value"] for a in case["assertions"] if a["assertion_type"] == "regex"]
		self.assertEqual(regexes[-2:], ["Apply for Leave", "Docu"])

	def test_an_eval_case_that_exists_is_not_added_again(self):
		with (
			patch("frappe.db.get_value", return_value="SUITE-1"),
			patch("frappe.db.exists", return_value=True),
			patch("frappe.get_doc") as get_doc,
		):
			patch_module.add_eval_case("AGENT-1", "MODEL-1")
		get_doc.assert_not_called()

	def route(self, intent: str):
		"""Where the edited classifier sends intent, and the library call it made."""
		asked = []

		def output_of(kind):
			def output(*args):
				asked.append((kind, *args))
				return {"response": "sent"}

			return output

		namespace = {
			"intent": intent,
			"large": False,
			"result": {},
			"context_docname": "CONV-1",
			"turn": {"diagram_name": "My Map"},
			"message": "Add a form for Add up",
			"data": {"step": "Add up"},
			"update_turn": lambda *args, **kwargs: None,
			"import_script": lambda name: SimpleNamespace(
				form_step_output=output_of("form"), script_step_output=output_of("script")
			),
		}
		edited = with_edits(CLASSIFIER, (patch_module.ALLOWED, patch_module.BRANCH))
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(edited, namespace)
		return namespace, asked
