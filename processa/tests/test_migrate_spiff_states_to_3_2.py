# Copyright (c) 2026, one-fm and contributors
"""Saved 1.4 states parked at an event-based gateway resume on SpiffWorkflow 3.2.0 once migrated to 1.5."""

from __future__ import annotations

import copy
import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model
from processa.patches.v1_0 import migrate_spiff_states_to_3_2 as migration
from processa.processa_engine import engine
from processa.processa_engine.engine import serializer

MESSAGES = """
  <bpmn:message id="m_edit" name="ToDo_Edit_Action" />
  <bpmn:message id="m_delete" name="ToDo_Delete_Action" />
  <bpmn:message id="m_chat" name="ChatConversation_Message_Action" />
  <bpmn:message id="m_close" name="ChatConversation_Close_Action" />"""

TODO_MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d_todo" targetNamespace="t">{MESSAGES}
  <bpmn:process id="spiff_todo_gate" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:eventBasedGateway id="gate"><bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing><bpmn:outgoing>f3</bpmn:outgoing></bpmn:eventBasedGateway>
    <bpmn:intermediateCatchEvent id="updated" name="ToDo is Updated"><bpmn:incoming>f2</bpmn:incoming><bpmn:outgoing>f4</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_edit" /></bpmn:intermediateCatchEvent>
    <bpmn:intermediateCatchEvent id="deleted" name="ToDo is Deleted"><bpmn:incoming>f3</bpmn:incoming><bpmn:outgoing>f5</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_delete" /></bpmn:intermediateCatchEvent>
    <bpmn:scriptTask id="validate" name="Validate ToDo (Update)"><bpmn:incoming>f4</bpmn:incoming><bpmn:outgoing>f6</bpmn:outgoing><bpmn:script>branch = "update"</bpmn:script></bpmn:scriptTask>
    <bpmn:scriptTask id="sync" name="Check Google Sync Settings"><bpmn:incoming>f5</bpmn:incoming><bpmn:outgoing>f7</bpmn:outgoing><bpmn:script>branch = "delete"</bpmn:script></bpmn:scriptTask>
    <bpmn:endEvent id="e1"><bpmn:incoming>f6</bpmn:incoming></bpmn:endEvent>
    <bpmn:endEvent id="e2"><bpmn:incoming>f7</bpmn:incoming></bpmn:endEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="gate" />
    <bpmn:sequenceFlow id="f2" sourceRef="gate" targetRef="updated" />
    <bpmn:sequenceFlow id="f3" sourceRef="gate" targetRef="deleted" />
    <bpmn:sequenceFlow id="f4" sourceRef="updated" targetRef="validate" />
    <bpmn:sequenceFlow id="f5" sourceRef="deleted" targetRef="sync" />
    <bpmn:sequenceFlow id="f6" sourceRef="validate" targetRef="e1" />
    <bpmn:sequenceFlow id="f7" sourceRef="sync" targetRef="e2" />
  </bpmn:process>
</bpmn:definitions>"""

CHAT_MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d_chat" targetNamespace="t">{MESSAGES}
  <bpmn:process id="spiff_chat_loop" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:scriptTask id="open" name="Open Chat"><bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing><bpmn:script>turns = 0</bpmn:script></bpmn:scriptTask>
    <bpmn:exclusiveGateway id="loop"><bpmn:incoming>f2</bpmn:incoming><bpmn:incoming>f6</bpmn:incoming><bpmn:outgoing>f3</bpmn:outgoing></bpmn:exclusiveGateway>
    <bpmn:eventBasedGateway id="wait" name="Waiting for User Message"><bpmn:incoming>f3</bpmn:incoming><bpmn:outgoing>f4</bpmn:outgoing><bpmn:outgoing>f7</bpmn:outgoing></bpmn:eventBasedGateway>
    <bpmn:intermediateCatchEvent id="received" name="Message Received"><bpmn:incoming>f4</bpmn:incoming><bpmn:outgoing>f5</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_chat" /></bpmn:intermediateCatchEvent>
    <bpmn:scriptTask id="save" name="Save User Message"><bpmn:incoming>f5</bpmn:incoming><bpmn:outgoing>f6</bpmn:outgoing><bpmn:script>turns = turns + 1</bpmn:script></bpmn:scriptTask>
    <bpmn:intermediateCatchEvent id="closed" name="Conversation Closed"><bpmn:incoming>f7</bpmn:incoming><bpmn:outgoing>f8</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_close" /></bpmn:intermediateCatchEvent>
    <bpmn:endEvent id="e"><bpmn:incoming>f8</bpmn:incoming></bpmn:endEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="open" />
    <bpmn:sequenceFlow id="f2" sourceRef="open" targetRef="loop" />
    <bpmn:sequenceFlow id="f3" sourceRef="loop" targetRef="wait" />
    <bpmn:sequenceFlow id="f4" sourceRef="wait" targetRef="received" />
    <bpmn:sequenceFlow id="f5" sourceRef="received" targetRef="save" />
    <bpmn:sequenceFlow id="f6" sourceRef="save" targetRef="loop" />
    <bpmn:sequenceFlow id="f7" sourceRef="wait" targetRef="closed" />
    <bpmn:sequenceFlow id="f8" sourceRef="closed" targetRef="e" />
  </bpmn:process>
</bpmn:definitions>"""

NESTED_MAP = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d_nested" targetNamespace="t">{MESSAGES}
  <bpmn:process id="spiff_nested_gate" isExecutable="true">
    <bpmn:startEvent id="s"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>
    <bpmn:subProcess id="inner" name="Inner Wait">
      <bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing>
      <bpmn:startEvent id="is"><bpmn:outgoing>g1</bpmn:outgoing></bpmn:startEvent>
      <bpmn:eventBasedGateway id="inner_gate"><bpmn:incoming>g1</bpmn:incoming><bpmn:outgoing>g2</bpmn:outgoing><bpmn:outgoing>g3</bpmn:outgoing></bpmn:eventBasedGateway>
      <bpmn:intermediateCatchEvent id="inner_edit" name="Inner Edit"><bpmn:incoming>g2</bpmn:incoming><bpmn:outgoing>g4</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_edit" /></bpmn:intermediateCatchEvent>
      <bpmn:intermediateCatchEvent id="inner_delete" name="Inner Delete"><bpmn:incoming>g3</bpmn:incoming><bpmn:outgoing>g5</bpmn:outgoing><bpmn:messageEventDefinition messageRef="m_delete" /></bpmn:intermediateCatchEvent>
      <bpmn:endEvent id="ie1"><bpmn:incoming>g4</bpmn:incoming></bpmn:endEvent>
      <bpmn:endEvent id="ie2"><bpmn:incoming>g5</bpmn:incoming></bpmn:endEvent>
      <bpmn:sequenceFlow id="g1" sourceRef="is" targetRef="inner_gate" />
      <bpmn:sequenceFlow id="g2" sourceRef="inner_gate" targetRef="inner_edit" />
      <bpmn:sequenceFlow id="g3" sourceRef="inner_gate" targetRef="inner_delete" />
      <bpmn:sequenceFlow id="g4" sourceRef="inner_edit" targetRef="ie1" />
      <bpmn:sequenceFlow id="g5" sourceRef="inner_delete" targetRef="ie2" />
    </bpmn:subProcess>
    <bpmn:endEvent id="e"><bpmn:incoming>f2</bpmn:incoming></bpmn:endEvent>
    <bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="inner" />
    <bpmn:sequenceFlow id="f2" sourceRef="inner" targetRef="e" />
  </bpmn:process>
</bpmn:definitions>"""

MODELS = {"spiff_todo_gate": TODO_MAP, "spiff_chat_loop": CHAT_MAP, "spiff_nested_gate": NESTED_MAP}
INSTANCE_FIELDS = ("workflow_state", "serialized_spec")


def _model_name(process_id: str) -> str:
	return f"Spiff Migration {process_id}"


def _compile_models() -> None:
	for process_id, xml in MODELS.items():
		name = _model_name(process_id)
		if frappe.db.exists("BPMN Process Model", name):
			frappe.delete_doc("BPMN Process Model", name, force=True)
		model = frappe.new_doc("BPMN Process Model")
		model.name = name
		model.title = name
		model.process_id = process_id
		model.bpmn_xml = xml
		model.version = 1
		model.insert()
		compile_process_model(name)


def _instance(process_id: str):
	inst = frappe.new_doc("BPMN Process Instance")
	inst.process_model = _model_name(process_id)
	inst.context_doctype = "Process Implementation"
	inst.context_docname = f"SPIFF-MIGRATION-{process_id}"
	inst.flags.ignore_links = True
	inst.insert()
	inst.start()
	inst.reload()
	return inst


def _task_maps(state: dict):
	subprocess_specs = state.get("subprocess_specs") or {}
	yield state["tasks"], state["spec"]["task_specs"]
	for subprocess in (state.get("subprocesses") or {}).values():
		yield subprocess["tasks"], subprocess_specs[subprocess["spec"]]["task_specs"]


def _as_saved_on_alpha(state: dict) -> dict:
	"""The shape SpiffWorkflow 3.1.3a saved: each gateway branch holds its own message and waits while the gateway waits."""
	state = copy.deepcopy(state)
	state["serializer_version"] = "1.4"
	for spec in [state["spec"], *(state.get("subprocess_specs") or {}).values()]:
		task_specs = spec["task_specs"]
		for gateway in task_specs.values():
			if gateway.get("typename") == "EventBasedGateway":
				branches = zip(
					gateway["outputs"], gateway["event_definition"]["event_definitions"], strict=True
				)
				for name, definition in branches:
					task_specs[name]["event_definition"] = copy.deepcopy(definition)
	for tasks, task_specs in _task_maps(state):
		for task in tasks.values():
			is_gateway = task_specs[task["task_spec"]].get("typename") == "EventBasedGateway"
			if is_gateway and task["state"] == engine.TaskState.WAITING:
				for child in task["children"]:
					tasks[child]["state"] = engine.TaskState.WAITING
	return state


def _rewrite(inst, change) -> None:
	for fieldname in INSTANCE_FIELDS:
		if inst.get(fieldname):
			state = json.loads(inst.get(fieldname))
			inst.db_set(fieldname, json.dumps(change(state)), update_modified=False)
	inst.reload()


def _park_as_alpha(inst) -> None:
	_rewrite(inst, _as_saved_on_alpha)


def _migrate(inst) -> None:
	def migrated(state: dict) -> dict:
		migration.migrate_state(state)
		return state

	_rewrite(inst, migrated)


def _workflow(inst):
	inst.reload()
	return engine.restore_workflow(json.loads(inst.workflow_state))


def _names(wf, state) -> list[str]:
	return sorted(t.task_spec.bpmn_name for t in wf.get_tasks(state=state) if t.task_spec.bpmn_name)


def _turns(wf) -> int | None:
	waiting = wf.get_tasks(state=engine.TaskState.WAITING)
	task = waiting[0] if waiting else wf.last_task
	return task.data.get("turns")


class TestMigratedStatesResume(FrappeTestCase):
	def setUp(self):
		_compile_models()

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def test_an_unmigrated_alpha_state_converts_on_load_and_takes_the_edit_branch(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		inst.receive_message("ToDo_Edit_Action")
		inst.reload()
		self.assertEqual(inst.status, "Completed")
		self.assertEqual(json.loads(inst.workflow_state)["serializer_version"], "1.5")
		completed = _names(_workflow(inst), engine.TaskState.COMPLETED)
		self.assertIn("Validate ToDo (Update)", completed)
		self.assertNotIn("Check Google Sync Settings", completed)

	def test_an_unmigrated_alpha_chat_saves_each_turn_and_parks_again(self):
		inst = _instance("spiff_chat_loop")
		_park_as_alpha(inst)
		for turn in (1, 2):
			inst.receive_message("ChatConversation_Message_Action")
			wf = _workflow(inst)
			self.assertEqual(_turns(wf), turn)
			self.assertEqual(_names(wf, engine.TaskState.WAITING), ["Waiting for User Message"])

	def test_a_new_instance_starts_from_an_unmigrated_spec(self):
		name = _model_name("spiff_todo_gate")
		spec = _as_saved_on_alpha(
			json.loads(frappe.db.get_value("BPMN Process Model", name, "serialized_spec"))
		)
		frappe.db.set_value("BPMN Process Model", name, "serialized_spec", json.dumps(spec))

		inst = _instance("spiff_todo_gate")
		self.assertEqual(
			[t.task_spec.bpmn_id for t in _workflow(inst).get_tasks(state=engine.TaskState.WAITING)],
			["gate"],
		)
		inst.receive_message("ToDo_Delete_Action")
		self.assertIn("Check Google Sync Settings", _names(_workflow(inst), engine.TaskState.COMPLETED))

	def test_loading_leaves_the_saved_dict_unchanged(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		saved = json.loads(inst.workflow_state)
		before = copy.deepcopy(saved)
		engine.restore_workflow(saved)
		self.assertEqual(saved, before)

	def test_an_engine_that_reads_1_4_loads_the_state_unchanged(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		saved = json.loads(inst.workflow_state)
		with patch.object(serializer, "SERIALIZER_VERSION", "1.4"):
			self.assertEqual(engine.to_current_format(saved), saved)
		self.assertEqual(engine.to_current_format(saved)["serializer_version"], "1.5")

	def test_a_migrated_todo_takes_the_edit_branch(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		_migrate(inst)
		inst.receive_message("ToDo_Edit_Action")
		completed = _names(_workflow(inst), engine.TaskState.COMPLETED)
		self.assertIn("Validate ToDo (Update)", completed)
		self.assertNotIn("Check Google Sync Settings", completed)

	def test_a_migrated_todo_takes_the_delete_branch(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		_migrate(inst)
		inst.receive_message("ToDo_Delete_Action")
		completed = _names(_workflow(inst), engine.TaskState.COMPLETED)
		self.assertIn("Check Google Sync Settings", completed)
		self.assertNotIn("Validate ToDo (Update)", completed)

	def test_a_migrated_chat_saves_the_message_and_parks_again(self):
		inst = _instance("spiff_chat_loop")
		_park_as_alpha(inst)
		_migrate(inst)
		inst.receive_message("ChatConversation_Message_Action")
		wf = _workflow(inst)
		self.assertEqual(_turns(wf), 1)
		self.assertEqual(_names(wf, engine.TaskState.WAITING), ["Waiting for User Message"])

	def test_a_parked_gateway_inside_a_subprocess_is_migrated(self):
		inst = _instance("spiff_nested_gate")
		_park_as_alpha(inst)
		parked = json.loads(inst.workflow_state)
		self.assertTrue(parked["subprocesses"])

		_migrate(inst)

		migrated = json.loads(inst.workflow_state)
		subprocess = next(iter(migrated["subprocesses"].values()))
		inner_specs = migrated["subprocess_specs"][subprocess["spec"]]["task_specs"]
		branches = [
			t for t in subprocess["tasks"].values() if t["task_spec"] in ("inner_edit", "inner_delete")
		]
		self.assertEqual({t["state"] for t in branches}, {engine.TaskState.MAYBE})
		self.assertEqual(inner_specs["inner_edit"]["event_definition"]["typename"], "NoneEventDefinition")
		inst.receive_message("ToDo_Edit_Action")
		self.assertTrue(inst.flags.bpmn_message_caught)
		self.assertTrue(_workflow(inst).completed)

	def test_a_migrated_spec_starts_a_new_instance_that_parks_at_its_first_wait(self):
		name = _model_name("spiff_todo_gate")
		spec = _as_saved_on_alpha(
			json.loads(frappe.db.get_value("BPMN Process Model", name, "serialized_spec"))
		)
		migration.migrate_state(spec)
		frappe.db.set_value("BPMN Process Model", name, "serialized_spec", json.dumps(spec))

		wf = _workflow(_instance("spiff_todo_gate"))

		self.assertEqual(
			[t.task_spec.bpmn_id for t in wf.get_tasks(state=engine.TaskState.WAITING)], ["gate"]
		)

	def test_a_gateway_in_a_loop_runs_each_turn_once_and_completes(self):
		inst = _instance("spiff_chat_loop")
		for turn in (1, 2):
			inst.receive_message("ChatConversation_Message_Action")
			wf = _workflow(inst)
			self.assertEqual(_turns(wf), turn)
			self.assertEqual(_names(wf, engine.TaskState.WAITING), ["Waiting for User Message"])
		inst.receive_message("ChatConversation_Close_Action")
		wf = _workflow(inst)
		self.assertTrue(wf.completed)
		self.assertEqual(_turns(wf), 2)

	def test_a_state_saved_without_a_version_is_migrated(self):
		inst = _instance("spiff_todo_gate")
		_park_as_alpha(inst)
		_rewrite(inst, lambda state: {k: v for k, v in state.items() if k != "serializer_version"})
		_migrate(inst)
		self.assertEqual(json.loads(inst.workflow_state)["serializer_version"], "1.5")
		inst.receive_message("ToDo_Edit_Action")
		self.assertIn("Validate ToDo (Update)", _names(_workflow(inst), engine.TaskState.COMPLETED))

	def test_a_state_already_at_1_5_is_left_alone(self):
		state = json.loads(_instance("spiff_todo_gate").workflow_state)
		again = copy.deepcopy(state)
		self.assertFalse(migration.migrate_state(again))
		self.assertEqual(again, state)


class TestMigrationPatch(FrappeTestCase):
	def setUp(self):
		_compile_models()
		self.model = _model_name("spiff_todo_gate")
		alpha_spec = _as_saved_on_alpha(
			json.loads(frappe.db.get_value("BPMN Process Model", self.model, "serialized_spec"))
		)
		frappe.db.set_value("BPMN Process Model", self.model, "serialized_spec", json.dumps(alpha_spec))
		self.parked = json.dumps(_as_saved_on_alpha(json.loads(_instance("spiff_todo_gate").workflow_state)))
		self.instances = {
			status: self._instance(status) for status in ("Active", "Suspended", "Completed", "Cancelled")
		}
		# keep the patch's per-batch commits out of the test database
		commit = patch.object(frappe.db, "commit")
		self.commit = commit.start()
		self.addCleanup(commit.stop)

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def _instance(self, status: str) -> str:
		inst = frappe.new_doc("BPMN Process Instance")
		inst.process_model = self.model
		inst.context_doctype = "Process Implementation"
		inst.context_docname = f"SPIFF-MIGRATION-{status}"
		inst.flags.ignore_links = True
		inst.insert()
		frappe.db.set_value(
			"BPMN Process Instance",
			inst.name,
			{"status": status, "workflow_state": self.parked, "serialized_spec": self.parked},
		)
		return inst.name

	def _version(self, doctype: str, name: str, fieldname: str) -> str:
		return json.loads(frappe.db.get_value(doctype, name, fieldname))["serializer_version"]

	def test_unfinished_instances_and_models_move_to_1_5_and_finished_instances_do_not(self):
		migration.migrate_saved_states()

		self.assertEqual(self._version("BPMN Process Model", self.model, "serialized_spec"), "1.5")
		for status in ("Active", "Suspended"):
			self.assertEqual(
				self._version("BPMN Process Instance", self.instances[status], "workflow_state"), "1.5"
			)
			self.assertEqual(
				frappe.db.get_value("BPMN Process Instance", self.instances[status], "serialized_spec"),
				self.parked,
			)
		for status in ("Completed", "Cancelled"):
			self.assertEqual(
				frappe.db.get_value("BPMN Process Instance", self.instances[status], "workflow_state"),
				self.parked,
			)

	def test_a_second_run_changes_no_row(self):
		migration.migrate_saved_states()
		before = frappe.get_all(
			"BPMN Process Instance",
			filters={"name": ["in", list(self.instances.values())]},
			fields=["name", "workflow_state", "serialized_spec", "modified"],
			order_by="name asc",
		)

		migration.migrate_saved_states()

		after = frappe.get_all(
			"BPMN Process Instance",
			filters={"name": ["in", list(self.instances.values())]},
			fields=["name", "workflow_state", "serialized_spec", "modified"],
			order_by="name asc",
		)
		self.assertEqual(after, before)

	def test_each_batch_is_committed(self):
		with patch.object(migration, "BATCH_SIZE", 1):
			migration.migrate_saved_states()
		models = frappe.db.count("BPMN Process Model")
		instances = frappe.db.count(
			"BPMN Process Instance", {"status": ["in", migration.UNFINISHED_STATUSES]}
		)
		self.assertEqual(self.commit.call_count, models + instances)

	def test_the_patch_queues_the_conversion_and_changes_no_row(self):
		with (
			patch.object(migration, "version", return_value="3.2.0"),
			patch.object(frappe, "enqueue") as enqueue,
		):
			migration.execute()
		enqueue.assert_called_once()
		self.assertEqual(
			enqueue.call_args.args[0],
			"processa.patches.v1_0.migrate_spiff_states_to_3_2.migrate_saved_states",
		)
		self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])
		self.assertEqual(
			self._version("BPMN Process Instance", self.instances["Active"], "workflow_state"), "1.4"
		)

	def test_a_row_saved_after_it_was_read_is_not_overwritten(self):
		name = self.instances["Active"]
		newer = json.dumps({**json.loads(self.parked), "serializer_version": "1.5", "saved_by": "request"})
		frappe.db.set_value("BPMN Process Instance", name, "workflow_state", newer, update_modified=False)

		migration._migrate_field("BPMN Process Instance", name, "workflow_state", self.parked)

		self.assertEqual(frappe.db.get_value("BPMN Process Instance", name, "workflow_state"), newer)

	def test_a_row_unchanged_since_it_was_read_is_converted(self):
		name = self.instances["Active"]
		migration._migrate_field("BPMN Process Instance", name, "workflow_state", self.parked)
		self.assertEqual(self._version("BPMN Process Instance", name, "workflow_state"), "1.5")

	def test_it_refuses_to_run_on_an_engine_older_than_3_2(self):
		with patch.object(migration, "version", return_value="3.1.3a1782504856"):
			with self.assertRaises(frappe.ValidationError):
				migration.execute()
		self.assertEqual(
			self._version("BPMN Process Instance", self.instances["Active"], "workflow_state"), "1.4"
		)
