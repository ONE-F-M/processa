# Copyright (c) 2026, one-fm and contributors
"""A script task on a called map runs inside its caller's instance, so approvals filed under the called map count there."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_skills.tools import shape_tools
from processa.processa_engine.engine import _make_script_engine
from processa.tests.test_import_script import _map_xml

FLAGGED = "Called Map Approval: Read Brief"
FLAGGED_BODY = (
	'from processa.agents_sandbox.criteria import branch_summary\nresult["ran"] = callable(branch_summary)\n'
)
CALLER_PROCESS = "Called Map Approval Caller"
CALLED_PROCESS = "Called Map Approval Called"
OTHER_PROCESS = "Called Map Approval Other"
CALLED_ID = "called_map_approval_child"
TASK = f"{CALLED_ID}_s0"


class _TaskSpec:
	bpmn_id = TASK
	name = TASK


class _Task:
	def __init__(self):
		self.data = {}
		self.task_spec = _TaskSpec()


class TestCalledMapScriptApprovals(FrappeTestCase):
	def setUp(self):
		super().setUp()
		for name in frappe.get_all(
			"Script Approval Request", filters={"server_script": FLAGGED}, pluck="name"
		):
			frappe.delete_doc("Script Approval Request", name, force=True)
		if frappe.db.exists("Server Script", FLAGGED):
			frappe.delete_doc("Server Script", FLAGGED, force=True)
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": FLAGGED,
				"script_type": "API",
				"api_method": "called_map_approval_read_brief",
				"script": FLAGGED_BODY,
			}
		).insert()
		self._model("Called Map Approval Child", CALLED_ID, _map_xml(CALLED_ID, [FLAGGED]), CALLED_PROCESS)
		other_xml = _map_xml("called_map_approval_other", [FLAGGED]).replace(
			"called_map_approval_other_s0", TASK
		)
		self._model("Called Map Approval Other", "called_map_approval_other", other_xml, OTHER_PROCESS)
		parent = self._model(
			"Called Map Approval Parent",
			"called_map_approval_parent",
			_map_xml("called_map_approval_parent", [], called=CALLED_ID),
			CALLER_PROCESS,
		)
		self.instance = frappe._dict(process_model=parent, context_doctype="", context_docname="")

	def _model(self, name, process_id, xml, process):
		if not frappe.db.exists("Process", process):
			frappe.get_doc(
				{
					"doctype": "Process",
					"process_name": process,
					"description": process,
					"process_owner": "Administrator",
				}
			).insert()
		if frappe.db.exists("BPMN Process Model", name):
			frappe.delete_doc("BPMN Process Model", name, force=1)
		doc = frappe.new_doc("BPMN Process Model")
		doc.update({"name": name, "title": name, "process_id": process_id, "version": 1, "bpmn_xml": xml})
		doc.insert()
		frappe.db.set_value("BPMN Process Model", name, "process_name", process)
		return name

	def _approve(self, process):
		request = frappe.get_doc(
			{
				"doctype": "Script Approval Request",
				"process_name": process,
				"script_task": TASK,
				"server_script": FLAGGED,
			}
		).insert()
		request.db_set("status", "Approved")

	def _run_tool(self):
		task = shape_tools._synthetic_task(TASK, {})
		shape_tools._run_server_script(self.instance, FLAGGED, task, TASK)
		return task.data

	def _run_script_task(self):
		engine = _make_script_engine(
			script_task_extensions={TASK: {"serverScript": FLAGGED}}, instance=self.instance
		)
		task = _Task()
		engine._run_frappe_server_script(FLAGGED, task)
		return task.data

	def test_script_task_counts_an_approval_filed_under_the_called_map(self):
		self._approve(CALLED_PROCESS)
		self.assertTrue(self._run_script_task()["ran"])

	def test_agent_tool_counts_an_approval_filed_under_the_called_map(self):
		self._approve(CALLED_PROCESS)
		self.assertTrue(self._run_tool()["ran"])

	def test_an_approval_filed_under_the_caller_still_counts(self):
		self._approve(CALLER_PROCESS)
		self.assertTrue(self._run_tool()["ran"])

	def test_without_an_approval_the_script_is_blocked(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			self._run_script_task()
		self.assertIn("needs approval", str(caught.exception))

	def test_an_approval_under_a_map_the_caller_does_not_call_is_ignored(self):
		self._approve(OTHER_PROCESS)
		with self.assertRaises(frappe.ValidationError):
			self._run_tool()
