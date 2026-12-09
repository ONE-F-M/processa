# Copyright (c) 2026, one-fm and contributors
"""Docu reads a DocType's workflow, and says where a field it added now sits.

Part A: READ_WORKFLOW routing, the read-only tool and the patch that installs them.
Part B: the placement text is computed from the field order, and a field first in a section is anchored
to that section instead of landing after the previous section or at the end of the form.
"""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api import docu_placement, docu_workflows
from processa.patches.v1_0 import docu_reads_workflows as fix
from processa.patches.v1_0.chat_agents_post_failed_turn_error import apply_edit
from processa.processa_engine.agent_runtime.turn_state import clear_turn, get_turn, set_turn

CONVERSATION = "_test_docu_read_workflow"
NO_ROLE_USER = "docu-read-workflow-probe@example.com"

# The shape of the live Classify Intent script around the two anchors.
CLASSIFY = (
	"exists = False\n"
	'if intent not in ("CREATE", "MODIFY", "EDIT_FIELD_PROPERTY", "DISAMBIGUATE") and intent not in _cheap_intents:\n'
	'    intent = "MODIFY" if exists else "CREATE"\n'
	'nxt = {"DISAMBIGUATE": "clarify", "EDIT_FIELD_PROPERTY": "edit_field_property"}.get(intent, "write_schema")\n'
)
PROMPT = 'Intents:\n- CREATE a form\n- MODIFY a form\n- DISAMBIGUATE when unclear\nReturn {"intent": "CREATE|MODIFY|DISAMBIGUATE|SMALL_TALK"}'


def _classify(script, intent):
	scope = {"intent": intent, "_cheap_intents": ()}
	exec(script, scope)
	return scope["intent"], scope["nxt"]


def _patched_classify():
	text = CLASSIFY
	for anchor, replacement in ((fix.ACCEPT_OLD, fix.ACCEPT_NEW), (fix.ROUTE_OLD, fix.ROUTE_NEW)):
		text = apply_edit(text, anchor, replacement)
	return text


class TestReadWorkflowRouting(FrappeTestCase):
	def test_a_workflow_question_routes_to_read_workflow(self):
		self.assertEqual(_classify(_patched_classify(), "READ_WORKFLOW"), ("READ_WORKFLOW", "read_workflow"))

	def test_it_does_not_go_through_write_schema_or_clarify(self):
		_intent, nxt = _classify(_patched_classify(), "READ_WORKFLOW")
		self.assertNotIn(nxt, ("write_schema", "clarify"))
		# Before the patch the intent was not accepted and fell back to a schema rewrite.
		self.assertEqual(_classify(CLASSIFY, "READ_WORKFLOW"), ("CREATE", "write_schema"))

	def test_other_routes_are_untouched(self):
		self.assertEqual(_classify(_patched_classify(), "DISAMBIGUATE"), ("DISAMBIGUATE", "clarify"))
		self.assertEqual(_classify(_patched_classify(), "MODIFY"), ("MODIFY", "write_schema"))

	def test_the_classifier_edits_are_idempotent(self):
		once = _patched_classify()
		again = once
		for anchor, replacement in ((fix.ACCEPT_OLD, fix.ACCEPT_NEW), (fix.ROUTE_OLD, fix.ROUTE_NEW)):
			again = apply_edit(again, anchor, replacement)
		self.assertEqual(once, again)

	def test_the_classifier_prompt_gets_a_case_and_the_enum_entry(self):
		taught = fix._teach_classifier(PROMPT)
		self.assertIn("- READ_WORKFLOW:", taught)
		self.assertIn("never designs or changes a form", taught)
		self.assertIn("|READ_WORKFLOW|DISAMBIGUATE|", taught)
		self.assertEqual(fix._teach_classifier(taught), taught)

	def test_the_system_prompt_line_forbids_redesign(self):
		self.assertIn("call read_workflow, then finalize", fix.SYSTEM_NEW)
		self.assertIn("do not call write_schema or clarify", fix.SYSTEM_NEW)
		self.assertTrue(fix.SYSTEM_NEW.startswith(fix.SYSTEM_OLD))


class TestReadWorkflowPatch(FrappeTestCase):
	def test_the_tool_name_uses_an_en_dash_and_is_in_the_shape(self):
		self.assertEqual(fix.READ_SCRIPT, "Docu \u2013 Tool Read Workflow")
		self.assertIn(f'spiffworkflow:scriptName="{fix.READ_SCRIPT}"', fix.SHAPE)
		self.assertNotIn(" - Tool", fix.READ_SCRIPT)

	def test_a_site_without_the_docu_map_is_skipped(self):
		with (
			patch.object(frappe.db, "get_value", return_value=None),
			patch.object(fix, "_set_config") as config,
		):
			fix.execute()
		config.assert_not_called()

	def test_the_shape_is_added_once_and_the_map_recompiled(self):
		xml = "<bpmn:adHocSubProcess></bpmn:adHocSubProcess><bpmndi:BPMNPlane></bpmndi:BPMNPlane>"
		with (
			patch.object(frappe.db, "get_value", return_value=xml),
			patch.object(frappe.db, "set_value") as set_value,
			patch("processa.api.deploy.compile_process_model") as compile_map,
		):
			fix._add_shape()
			saved = set_value.call_args[0][3]
			self.assertIn('id="read_workflow"', saved)
			self.assertIn('id="read_workflow_di"', saved)
			compile_map.assert_called_once_with(fix.MAP)
		with (
			patch.object(frappe.db, "get_value", return_value=saved),
			patch.object(frappe.db, "set_value") as set_value,
			patch("processa.api.deploy.compile_process_model") as compile_map,
		):
			fix._add_shape()
		set_value.assert_not_called()
		compile_map.assert_not_called()


def _workflow(name, doctype, active, states, transitions):
	doc = frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": name,
			"document_type": doctype,
			"is_active": active,
			"workflow_state_field": "workflow_state",
			"states": [{"state": s, "doc_status": d, "allow_edit": r} for s, d, r in states],
			"transitions": [
				{"state": a, "action": act, "next_state": b, "allowed": r} for a, act, b, r in transitions
			],
		}
	)
	doc.flags.ignore_validate = True
	doc.flags.ignore_links = True
	doc.flags.ignore_mandatory = True
	doc.insert(ignore_permissions=True)  # test setup
	return doc


@contextmanager
def _acting_as(user):
	"""The person asking, as the tool runner sets it for a Server Script."""
	before = frappe.flags.get("requesting_user")
	frappe.flags.requesting_user = user
	try:
		yield
	finally:
		frappe.flags.requesting_user = before


def _admin():
	return _acting_as("Administrator")


class TestReadWorkflowTool(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Workflow", filters={"name": ("like", "_Test Note Flow%")}, pluck="name"):
			frappe.delete_doc("Workflow", name, force=True, ignore_permissions=True)  # test cleanup
		clear_turn(CONVERSATION)

	def test_the_target_is_the_open_doctype_or_the_one_named(self):
		self.assertEqual(
			docu_workflows.doctype_for_workflow_question("Note", "does the open form have a workflow?"),
			"Note",
		)
		self.assertEqual(
			docu_workflows.doctype_for_workflow_question("Note", "does ToDo have a workflow?"), "ToDo"
		)
		self.assertEqual(
			docu_workflows.doctype_for_workflow_question("", "does ToDo have a workflow?"), "ToDo"
		)

	def test_this_and_it_mean_the_open_doctype_even_when_another_is_mentioned(self):
		ask = docu_workflows.doctype_for_workflow_question
		self.assertEqual(ask("Note", "does this have a workflow for ToDo approvals?"), "Note")
		self.assertEqual(ask("Note", "does it already have a workflow?"), "Note")
		self.assertEqual(ask("Note", "does todo have a workflow?"), "ToDo")  # case does not matter

	def test_an_unknown_name_is_never_swapped_for_the_open_doctype(self):
		ask = docu_workflows.doctype_for_workflow_question
		self.assertEqual(ask("Note", "does Zzz Missing Form have a workflow?"), "Zzz Missing Form")
		self.assertEqual(ask("", "does Zzz Missing Form have a workflow?"), "Zzz Missing Form")
		self.assertEqual(ask("Note", "does the form have a workflow?"), "Note")
		with _admin(), self.assertRaises(frappe.ValidationError) as caught:
			docu_workflows.read_doctype_workflows(ask("Note", "does Zzz Missing Form have a workflow?"))
		self.assertIn("Zzz Missing Form", str(caught.exception))

	def test_the_script_body_imports_only_modules_that_exist(self):
		# The tests used to run the body through as_deployed, which hid an import of a module that was gone.
		self.assertNotIn("processa.agents.", fix.READ_SCRIPT_BODY)
		compile(fix.READ_SCRIPT_BODY, "read_workflow", "exec")

	def test_an_unknown_named_doctype_is_kept_as_written(self):
		self.assertEqual(
			docu_workflows.doctype_for_workflow_question("Note", 'does "Zzz Missing Form" have a workflow?'),
			"Zzz Missing Form",
		)

	def test_a_workflow_is_read_with_states_and_transitions(self):
		_workflow(
			"_Test Note Flow",
			"Note",
			1,
			[("Draft", "0", "All"), ("Approved", "1", "System Manager")],
			[("Draft", "Approve", "Approved", "System Manager")],
		)
		with _admin():
			result = docu_workflows.read_doctype_workflows("Note")
		mine = [w for w in result["workflows"] if w["name"].startswith("_Test")]
		self.assertEqual([w["name"] for w in mine], ["_Test Note Flow"])
		flow = mine[0]
		self.assertTrue(flow["active"])
		self.assertEqual(
			flow["states"][1], {"state": "Approved", "doc_status": 1, "allow_edit": "System Manager"}
		)
		self.assertEqual(
			flow["transitions"],
			[{"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "System Manager"}],
		)
		reply = docu_workflows.workflow_reply(result)
		for text in (
			"_Test Note Flow",
			"active",
			"Draft",
			"Submitted",
			"System Manager",
			"Draft \u2192 Approve \u2192 Approved",
		):
			self.assertIn(text, reply)

	def test_several_workflows_are_all_listed_and_the_active_one_flagged(self):
		_workflow("_Test Note Flow A", "Note", 0, [("Draft", "0", "All")], [])
		_workflow("_Test Note Flow B", "Note", 1, [("Open", "0", "All")], [])
		with _admin():
			result = docu_workflows.read_doctype_workflows("Note")
		mine = {w["name"]: w["active"] for w in result["workflows"] if w["name"].startswith("_Test")}
		self.assertEqual(mine, {"_Test Note Flow A": False, "_Test Note Flow B": True})
		reply = docu_workflows.workflow_reply(result)
		self.assertIn("2 workflows", reply)
		self.assertIn("**_Test Note Flow B** (active)", reply)
		self.assertIn("**_Test Note Flow A** (not active)", reply)

	def test_no_workflow_says_it_was_checked_and_offers_logix(self):
		get_all = frappe.get_all

		def no_workflows(doctype, *args, **kwargs):
			return [] if doctype == "Workflow" else get_all(doctype, *args, **kwargs)

		with _admin(), patch("processa.api.docu_workflows.frappe.get_all", side_effect=no_workflows):
			reply = docu_workflows.workflow_reply(docu_workflows.read_doctype_workflows("Tag"))
		self.assertIn("I checked this site", reply)
		self.assertIn("Tag has no workflow", reply)
		self.assertIn("Logix", reply)
		self.assertNotIn("cannot check", reply.lower())
		self.assertNotIn("can't check", reply.lower())

	def test_an_unknown_doctype_error_names_it(self):
		with _admin(), self.assertRaises(frappe.ValidationError) as caught:
			docu_workflows.read_doctype_workflows("Zzz Missing Form")
		self.assertIn("Zzz Missing Form", str(caught.exception))

	def test_no_permission_on_workflow_is_relayed(self):
		if not frappe.db.exists("User", NO_ROLE_USER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": NO_ROLE_USER,
					"first_name": "Docu probe",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)  # test setup
		with _acting_as(NO_ROLE_USER):
			with self.assertRaises(frappe.PermissionError):
				docu_workflows.read_doctype_workflows("Note")

	def test_no_permission_on_the_doctype_is_relayed(self):
		def has_permission(doctype, ptype="read", doc=None, user=None, throw=False, **kwargs):
			if doctype == "Workflow":
				return True
			if throw:
				raise frappe.PermissionError(f"No permission for {doctype}")
			return False

		with _admin(), patch("processa.api.docu_workflows.frappe.has_permission", side_effect=has_permission):
			with self.assertRaises(frappe.PermissionError) as caught:
				docu_workflows.read_doctype_workflows("Note")
		self.assertIn("Note", str(caught.exception))

	def test_the_stage_replies_from_the_tool_result_and_relays_errors(self):
		for message, doctype, expected in (
			("does ToDo have a workflow?", "Note", "ToDo"),
			('does "Zzz Missing Form" have a workflow?', "Note", "DocType Zzz Missing Form does not exist"),
		):
			set_turn(CONVERSATION, {"user_text": message, "doctype": doctype, "session_state": {}})
			with _admin():
				exec(fix.READ_SCRIPT_BODY, {"frappe": frappe, "context_docname": CONVERSATION, "result": {}})
			output = get_turn(CONVERSATION)["output"]
			self.assertEqual(output["intent"], "READ_WORKFLOW")
			self.assertIn(expected, output["response"])
			self.assertIsNone(output["doctype_ir"])


def _row(fieldname, fieldtype="Data", label=""):
	return frappe._dict(
		fieldname=fieldname, fieldtype=fieldtype, label=label or fieldname.replace("_", " ").title()
	)


def _live_rows():
	return [
		_row("section_basics", "Section Break", "Basics"),
		_row("title"),
		_row("column_one", "Column Break", ""),
		_row("owner_name"),
		_row("section_details", "Section Break", "Details"),
		_row("description"),
		_row("status"),
	]


def _ir(live, extra):
	"""The IR as read from the live form, with new fields spliced in after the named live fieldname."""
	ir = [{"fieldname": d.fieldname, "fieldtype": d.fieldtype, "label": d.label} for d in live]
	for after, field in extra:
		at = next((i for i, f in enumerate(ir) if f["fieldname"] == after), -1) + 1
		ir.insert(at, field)
	return ir


class TestFieldPlacement(FrappeTestCase):
	def _place(self, live, ir):
		creates = docu_placement.creates(ir, live)
		anchors = docu_placement.new_field_anchors(ir, live, creates)
		rows = docu_placement.simulate_order(live, ir, anchors)
		return anchors, rows, docu_placement.placement_lines(rows, anchors, False)

	def test_a_field_first_in_the_top_section_is_anchored_to_that_section_not_appended(self):
		live = _live_rows()
		ir = _ir(
			live, [("section_basics", {"fieldname": "priority", "fieldtype": "Select", "label": "Priority"})]
		)
		anchors, rows, lines = self._place(live, ir)
		self.assertEqual(anchors, {"priority": "section_basics"})
		self.assertEqual([r["fieldname"] for r in rows][:3], ["section_basics", "priority", "title"])
		self.assertEqual(lines, ["Added Priority first in the Basics section, before Title."])

	def test_a_field_first_in_a_later_section_lands_in_that_section(self):
		live = _live_rows()
		ir = _ir(
			live, [("section_details", {"fieldname": "summary", "fieldtype": "Data", "label": "Summary"})]
		)
		anchors, _rows, lines = self._place(live, ir)
		# Not after the last field of the section above (owner_name).
		self.assertEqual(anchors, {"summary": "section_details"})
		self.assertEqual(lines, ["Added Summary first in the Details section, before Description."])

	def test_a_field_between_two_neighbours_names_both(self):
		live = _live_rows()
		ir = _ir(live, [("description", {"fieldname": "remarks", "fieldtype": "Data", "label": "Remarks"})])
		_, _, lines = self._place(live, ir)
		self.assertEqual(
			lines, ["Added Remarks in the Details section, after Description and before Status."]
		)

	def test_a_field_with_no_next_neighbour_is_last_in_its_section(self):
		live = _live_rows()
		ir = _ir(live, [("status", {"fieldname": "closed_on", "fieldtype": "Date", "label": "Closed On"})])
		_, _, lines = self._place(live, ir)
		self.assertEqual(lines, ["Added Closed On last in the Details section, after Status."])

	def test_a_column_break_is_not_a_neighbour(self):
		live = _live_rows()
		ir = _ir(live, [("column_one", {"fieldname": "phone", "fieldtype": "Data", "label": "Phone"})])
		_, _, lines = self._place(live, ir)
		self.assertEqual(lines, ["Added Phone in the Basics section, after Title and before Owner Name."])

	def test_new_fields_in_a_row_chain_after_each_other(self):
		live = _live_rows()
		ir = _ir(
			live,
			[
				("section_details", {"fieldname": "first_new", "fieldtype": "Data", "label": "First New"}),
				("first_new", {"fieldname": "second_new", "fieldtype": "Data", "label": "Second New"}),
			],
		)
		anchors, _, _ = self._place(live, ir)
		self.assertEqual(anchors, {"first_new": "section_details", "second_new": "first_new"})

	def test_a_form_with_no_section_break_says_the_top_section(self):
		rows = [
			{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
			{"fieldname": "new", "fieldtype": "Data", "label": "New"},
		]
		self.assertEqual(
			docu_placement.describe_field_placement(rows, "new"),
			"Added New last in the top section, after Title.",
		)

	def test_when_first_on_the_form_is_impossible_the_reply_says_where_it_went(self):
		live = [_row("title"), _row("status")]
		ir = [
			{"fieldname": "priority", "fieldtype": "Data", "label": "Priority"},
			{"fieldname": "title", "fieldtype": "Data"},
			{"fieldname": "status", "fieldtype": "Data"},
		]
		anchors, rows, lines = self._place(live, ir)
		self.assertEqual(anchors, {"priority": None})
		# Not appended after Status: it goes after the first live field.
		self.assertEqual([r["fieldname"] for r in rows], ["title", "priority", "status"])
		self.assertIn("I could not put it first on the form, so this is where it went.", lines[0])
		self.assertIn("in the top section, after Title and before Status", lines[0])

	def test_the_payload_gets_insert_after_from_the_anchor(self):
		live = _live_rows()
		payloads = [{"fieldname": "priority"}, {"fieldname": "orphan"}]
		docu_placement.set_insert_after(payloads, {"priority": "section_basics", "orphan": None}, live)
		self.assertEqual(payloads[0]["insert_after"], "section_basics")
		self.assertEqual(payloads[1]["insert_after"], "section_basics")  # the first live field

	def test_regression_top_section_of_a_form_with_several_sections(self):
		live = _live_rows()
		ir = _ir(
			live,
			[
				("section_basics", {"fieldname": "priority", "fieldtype": "Select", "label": "Priority"}),
				("section_details", {"fieldname": "summary", "fieldtype": "Data", "label": "Summary"}),
			],
		)
		_anchors, rows, lines = self._place(live, ir)
		names = [r["fieldname"] for r in rows]
		self.assertEqual(names.index("priority"), names.index("section_basics") + 1)
		self.assertEqual(names.index("summary"), names.index("section_details") + 1)
		self.assertLess(names.index("priority"), names.index("section_details"))
		# The reply is read off that same order.
		self.assertEqual(lines[0], "Added Priority first in the Basics section, before Title.")
		self.assertEqual(lines[1], "Added Summary first in the Details section, before Description.")

	def test_new_fields_are_seated_ahead_of_older_custom_fields_on_the_same_anchor(self):
		with (
			patch("processa.api.docu_placement.frappe.get_all", return_value=["ToDo-custom_old"]) as get_all,
			patch("processa.api.docu_placement.frappe.db.set_value") as set_value,
			patch("processa.api.docu_placement.frappe.db.commit"),
			patch("processa.api.docu_placement.frappe.clear_cache"),
		):
			docu_placement._seat_before_older_fields(
				"ToDo", {"custom_new": "section_top"}, {"custom_old", "title"}, "title"
			)
		self.assertEqual(get_all.call_args[1]["filters"]["insert_after"], "section_top")
		set_value.assert_called_once_with(
			"Custom Field", "ToDo-custom_old", "insert_after", "custom_new", update_modified=False
		)

	def test_a_new_field_with_no_previous_field_is_seated_behind_the_first_live_field(self):
		with (
			patch("processa.api.docu_placement.frappe.get_all", return_value=[]) as get_all,
			patch("processa.api.docu_placement.frappe.db.set_value") as set_value,
		):
			docu_placement._seat_before_older_fields("ToDo", {"custom_new": None}, {"title"}, "title")
		self.assertEqual(get_all.call_args[1]["filters"]["insert_after"], "title")
		set_value.assert_not_called()
