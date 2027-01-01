# Copyright (c) 2026, one-fm and contributors
"""The reply to a change says what is unconnected, where a branch starts and what was not checked."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import prosally_checks_the_change_is_complete as fix
from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA
from processa.patches.v1_0.prosally_scope_modify_to_subprocess import with_edits
from processa.tests.library import import_script

MAP = (
	'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="p">'
	'<bpmn:startEvent id="s"/><bpmn:exclusiveGateway id="g" name="Approved?"/><bpmn:endEvent id="e"/>'
	'<bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="g"/>'
	'<bpmn:sequenceFlow id="f2" sourceRef="g" targetRef="e" name="Approve"/>'
	"</bpmn:process></bpmn:definitions>"
)
BRANCH = (
	'<bpmn:userTask id="why" name="Enter Rejection Reason"/><bpmn:endEvent id="no" name="Rejected"/>'
	'<bpmn:sequenceFlow id="f3" sourceRef="g" targetRef="why" name="Reject"/>'
)
JOINED = '<bpmn:sequenceFlow id="f4" sourceRef="why" targetRef="no"/>'


class TestProsallyChecksTheChangeIsComplete(FrappeTestCase):
	def setUp(self):
		self.lib = import_script("ProsAlly: Lib Replies")
		functions = (DATA / fix.FUNCTIONS).read_text().lstrip()
		source = with_edits(
			(DATA / "prosally_lib_replies.py").read_text(), ((fix.ANCHOR, functions + fix.ANCHOR),)
		)
		exec(
			source, self.lib.__dict__
		)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

	def reply(self, added: str, links_checked: bool = True) -> str:
		after = MAP.replace("</bpmn:process>", added + "</bpmn:process>")
		return self.lib.checked_reply("I've updated the process.", MAP, after, links_checked)

	def test_a_half_finished_branch_is_said_to_be_incomplete(self):
		reply = self.reply(BRANCH)

		self.assertTrue(reply.startswith("This change is not complete"))
		self.assertIn("no path out of it", reply)
		self.assertIn("no path into it", reply)

	def test_a_joined_branch_names_where_it_starts(self):
		reply = self.reply(BRANCH + JOINED)

		self.assertNotIn("not complete", reply)
		self.assertIn("starts at the decision", reply)

	def test_an_unsaved_map_is_said_to_have_unchecked_links(self):
		self.assertIn("Save the map", self.reply(BRANCH + JOINED, False))
		self.assertNotIn("Save the map", self.reply(BRANCH + JOINED))

	def test_a_path_name_used_elsewhere_does_not_count_for_the_new_path(self):
		after = MAP.replace(
			"</bpmn:process>", BRANCH.replace(' name="Reject"', "") + JOINED + "</bpmn:process>"
		)

		reply = self.lib.checked_reply("Done.", MAP, after, True, "on a path called 'Approve'")

		self.assertIn("does not use it", reply)

	def test_a_second_path_with_the_same_name_is_reported(self):
		reply = self.reply(BRANCH.replace('name="Reject"/>', 'name="Approve"/>') + JOINED)

		self.assertIn("has two paths called", reply)
		self.assertIn("starts at the decision", reply)

	def test_the_tool_checks_a_map_before_the_reply_is_written(self):
		written = []
		context = frappe._dict(process_links_for_turn=lambda conversation: {"error": "no map"})
		tool = {
			"update_turn": lambda conversation, **kwargs: written.append(kwargs["output"]["response"]),
			"current_xml": MAP,
			"_layout_text": "on a path called 'Refuse'",
			"import_script": lambda name: context if name.endswith("Context") else self.lib,
		}
		exec(fix.CHECK, tool)  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval

		after = MAP.replace("</bpmn:process>", BRANCH + "</bpmn:process>")
		tool["update_turn"]("c", output={"response": "Done.", "bpmn_xml": after})

		self.assertIn("not complete", written[0])
		self.assertIn("Save the map", written[0])
		self.assertIn("Refuse", written[0])
