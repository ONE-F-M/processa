# Copyright (c) 2026, one-fm and contributors
"""Once a map is applied ProsAlly lists the steps with no form or script, briefs each, and asks about an unclear one."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_plans_the_work_for_every_step as patch_module
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script
from processa.tests.test_prosally_step_context import LIBRARY

SPIFF = "http://spiffworkflow.org/bpmn/schema/1.0/core"
SAID = (
	"Submit Leave Form takes the leave dates. Validate Leave rejects leave that starts in the past. "
	"Notify Employee emails the employee the outcome."
)
CLASSIFIER = """_brief = import_script("ProsAlly: Lib Brief Size")

if call:
    result["next"] = "call"
elif confirmed == "TASKS_TO_NONE":
    result["next"] = "none"
else:
    known = intent in frozenset({"DIAGNOSE", "SCRIPT_FOR_STEP"})
    if large:
        result["next"] = "proposal"
    elif intent == "SCRIPT_FOR_STEP":
        result["next"] = "script"
"""


def make_map(tasks: str) -> str:
	return (
		f'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:spiffworkflow="{SPIFF}">'
		f'<bpmn:process id="Process_1" name="Leave Request">{tasks}</bpmn:process></bpmn:definitions>'
	)


LEAVE_MAP = make_map(
	'<bpmn:startEvent id="start" name="Leave needed" />'
	'<bpmn:scriptTask id="validate" name="Validate Leave" />'
	'<bpmn:userTask id="submit" name="Submit Leave Form" />'
	'<bpmn:scriptTask id="notify" name="Notify Employee" />'
	'<bpmn:scriptTask id="done" name="Record Leave" spiffworkflow:serverScript="Record Leave Script" />'
	'<bpmn:userTask id="approve" name="Approve Leave" spiffworkflow:targetDoctype="Leave Application" />'
	'<bpmn:serviceTask id="email" name="Email Manager" />'
	'<bpmn:adHocSubProcess id="tools" name="Tools"><bpmn:scriptTask id="lookup" name="Validate Leave Dates" />'
	"</bpmn:adHocSubProcess>"
	'<bpmn:adHocSubProcess id="libraries" name="Libraries" spiffworkflow:scriptLibrary="true">'
	'<bpmn:scriptTask id="helpers" name="Helpers" /></bpmn:adHocSubProcess>'
	'<bpmn:sequenceFlow id="f1" sourceRef="start" targetRef="submit" />'
	'<bpmn:sequenceFlow id="f2" sourceRef="submit" targetRef="validate" />'
	'<bpmn:sequenceFlow id="f3" sourceRef="validate" targetRef="notify" />'
)


class TestWorkPlan(FrappeTestCase):
	def test_the_plan_lists_only_steps_with_no_form_or_script_forms_first(self):
		output = self.plan(LEAVE_MAP, SAID)
		rows = [(r["step"], r["needs"], r["agent"], r["status"]) for r in output["table"]["rows"]]
		self.assertEqual(
			rows,
			[
				("Submit Leave Form", "Form", "Docu", "Queued"),
				("Validate Leave", "Script", "Logix", "Waits for forms"),
				("Notify Employee", "Script", "Logix", "Waits for forms"),
				("Validate Leave Dates", "Script", "Logix", "Waits for forms"),
			],
		)
		self.assertEqual(output["table"]["title"], "Work plan: Leave Request")
		self.assertTrue(
			output["response"].startswith(
				"The map is saved. 4 steps need a form or a script. I am sending them to Docu and Logix now."
			)
		)
		self.assertEqual((output["intent"], output["action_intent"]), ("CLARIFY", "BUILD_ALL"))

	def test_a_brief_carries_what_was_said_the_documents_the_files_the_neighbours_and_the_earlier_forms(self):
		documents = [{"title": "Leave Policy", "excerpt": "Leave is approved by the line manager."}]
		output = self.plan(LEAVE_MAP, SAID, dms_documents=documents, files=["/private/files/policy.pdf"])
		brief = next(s["brief"] for s in output["work_plan"]["steps"] if s["step"] == "Validate Leave")
		self.assertIn("Write the script for the step Validate Leave.", brief)
		self.assertIn("It comes after: Submit Leave Form. It goes to: Notify Employee.", brief)
		self.assertIn("Validate Leave rejects leave that starts in the past.", brief)
		self.assertIn("Leave is approved by the line manager.", brief)
		self.assertIn("/private/files/policy.pdf", brief)
		self.assertIn("forms proposed for these earlier steps: Submit Leave Form", brief)

	def test_a_step_nobody_described_gets_one_question_and_the_rest_are_queued(self):
		output = self.plan(LEAVE_MAP, SAID.replace(" Notify Employee emails the employee the outcome.", ""))
		statuses = {r["step"]: (r["status"], r["status_theme"]) for r in output["table"]["rows"]}
		self.assertEqual(statuses["Notify Employee"], ("Needs your answer", "orange"))
		self.assertEqual(statuses["Submit Leave Form"], ("Queued", "gray"))
		self.assertEqual(output["response"].count("One question first"), 1)
		self.assertIn("what should Notify Employee do?", output["response"])

	def test_the_answer_goes_into_that_steps_brief_and_queues_it(self):
		first = self.plan(LEAVE_MAP, SAID.replace(" Notify Employee emails the employee the outcome.", ""))
		with patch.object(import_script(LIBRARY), "_open_plan", return_value=first["work_plan"]):
			output = import_script(LIBRARY).work_plan_output("CONV-1", {"user_text": "Email the outcome"}, "")
		step = next(s for s in output["work_plan"]["steps"] if s["step"] == "Notify Employee")
		self.assertEqual(step["status"], "Waits for forms")
		self.assertTrue(step["brief"].endswith("The person's answer:\nEmail the outcome"))
		self.assertEqual(output["response"], "Notify Employee is queued.")

	def test_a_message_with_no_open_question_is_not_taken_as_an_answer(self):
		self.assertIsNone(import_script(LIBRARY).work_plan_output("CONV-1", {"user_text": "Add a step"}, ""))

	def test_an_open_question_is_read_from_the_last_reply(self):
		first = self.plan(LEAVE_MAP, "nothing about the steps")
		conversation = frappe.get_doc({"doctype": "Chat Conversation", "title": "Work plan fixture"}).insert()
		frappe.get_doc(
			{
				"doctype": "Chat Message",
				"conversation": conversation.name,
				"message_type": "Bot",
				"text": first["response"],
				"metadata": frappe.as_json({"agent_result": first}),
			}
		).insert()
		output = import_script(LIBRARY).work_plan_output(conversation.name, {"user_text": "Dates"}, "")
		self.assertEqual(output["response"].split("\n\n")[0], "Submit Leave Form is queued.")
		self.assertNotIn("One question first", output["response"])
		self.assertEqual({s["status"] for s in output["work_plan"]["steps"]}, {"Queued", "Waits for forms"})

	def test_more_than_twenty_steps_are_capped_and_the_rest_counted(self):
		tasks = "".join(f'<bpmn:scriptTask id="t{n}" name="Step {n}" />' for n in range(23))
		output = self.plan(make_map(tasks), "")
		self.assertEqual(len(output["table"]["rows"]), 20)
		self.assertIn("3 more steps are left for the next pass.", output["response"])

	def test_a_person_who_cannot_create_scripts_is_told_scripts_are_only_drafted(self):
		frappe.flags.requesting_user = "Guest"
		self.addCleanup(frappe.flags.pop, "requesting_user", None)
		self.assertIn(
			"only someone who can create Server Scripts can apply them",
			self.plan(LEAVE_MAP, SAID)["response"],
		)
		frappe.flags.pop("requesting_user")
		self.assertNotIn("only someone who can create", self.plan(LEAVE_MAP, SAID)["response"])

	def test_a_map_with_nothing_to_build_plans_nothing(self):
		done = make_map(
			'<bpmn:scriptTask id="a" name="Record" spiffworkflow:serverScript="Record Script" />'
			'<bpmn:adHocSubProcess id="libraries" spiffworkflow:scriptLibrary="true">'
			'<bpmn:scriptTask id="helpers" name="Helpers" /></bpmn:adHocSubProcess>'
		)
		output = self.plan(done, SAID)
		self.assertEqual(output["response"], "Every step already has its form or script.")
		self.assertNotIn("table", output)

	def plan(self, xml: str, said: str, **turn):
		frappe.set_user("Administrator")
		return import_script(LIBRARY).work_plan_output(
			"CONV-1", {"current_xml": xml, "user_text": said, **turn}, "BUILD_ALL"
		)


class TestClassifierEdit(FrappeTestCase):
	def test_an_applied_map_is_planned_before_any_other_route(self):
		namespace = self.route(confirmed="BUILD_ALL", plan={"response": "plan"})
		self.assertEqual(namespace["result"], {"intent": "BUILD_ALL", "next": "finalize"})
		self.assertEqual(
			namespace["turns"],
			[{"intent": "BUILD_ALL", "confirmed": True, "output": {"response": "plan"}, "done": True}],
		)

	def test_a_turn_with_no_plan_takes_its_old_route(self):
		self.assertEqual(self.route(confirmed="TASKS_TO_NONE", plan=None)["result"], {"next": "none"})
		namespace = self.route(confirmed="", plan=None, intent="SCRIPT_FOR_STEP")
		self.assertEqual(namespace["result"], {"next": "script"})
		self.assertTrue(namespace["known"])

	def test_a_typed_request_to_build_everything_is_planned(self):
		namespace = self.route(confirmed="", plan=None, intent="BUILD_ALL")
		self.assertTrue(namespace["known"])
		self.assertEqual(namespace["result"], {"next": "finalize"})
		self.assertEqual(namespace["asked"][-1], ("CONV-1", {}, "BUILD_ALL"))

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

	def route(self, confirmed: str, plan, intent: str = ""):
		"""The names the edited classifier leaves behind for one turn."""
		asked, turns = [], []

		class Library:
			@staticmethod
			def work_plan_output(*args):
				asked.append(args)
				return plan if len(asked) == 1 else {"response": "typed"}

		namespace = {
			"confirmed": confirmed,
			"intent": intent,
			"call": None,
			"large": False,
			"result": {},
			"turn": {},
			"context_docname": "CONV-1",
			"update_turn": lambda _conversation, **kwargs: turns.append(kwargs),
			"import_script": lambda name: Library,
			"asked": asked,
			"turns": turns,
		}
		edits = (patch_module.LOAD, patch_module.PLAN, patch_module.ALLOWED, patch_module.BRANCH)
		# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
		exec(with_edits(CLASSIFIER, edits), namespace)
		return namespace
