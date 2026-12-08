# Copyright (c) 2026, one-fm and contributors
# WI-005113: a model imported into production must carry the Process Implementation it was built for,
# or the deployed message has nothing to correlate and the implementation stays Active.
#
# The BA site is never called: the helper that makes the HTTP request is patched.

from __future__ import annotations

from contextlib import ExitStack
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.deploy import compile_process_model, deliver_deployed_message
from processa.patches.v1_0 import backfill_process_implementation_on_models as backfill
from processa.processa_engine.maps import implementation_link
from processa.processa_engine.maps.saving import import_model
from processa.tests.test_process_model_deployed_message import _trivial_xml, _waiting_xml
from processa.processa_engine.triggers import PROCESS_MODEL_DEPLOYED_MESSAGE

LINK = "processa.processa_engine.maps.implementation_link"
PI_ACTIVE = "WI5113-IMP-ACTIVE"
PI_OTHER_ACTIVE = "WI5113-IMP-ACTIVE-2"
PI_DEPLOYED = "WI5113-IMP-DEPLOYED"
PI_LOCAL = "WI5113-IMP-LOCAL"
BA_CREDS = ("https://ba.example.test", "key", "secret")


class TestProcessImplementationLinkOnImport(FrappeTestCase):
	def setUp(self):
		self._models: list[str] = []
		self._instances: list[str] = []
		self._counter = 0

	def tearDown(self):
		for name in self._instances:
			if frappe.db.exists("BPMN Process Instance", name):
				frappe.delete_doc("BPMN Process Instance", name, force=True, ignore_permissions=True)
		for name in self._models:
			if frappe.db.exists("BPMN Process Model", name):
				frappe.delete_doc("BPMN Process Model", name, force=True, ignore_permissions=True)

	# ── helpers ─────────────────────────────────────────────────────────
	def _model(self, name, process_id, xml, implementation=None):
		if frappe.db.exists("BPMN Process Model", name):
			frappe.delete_doc("BPMN Process Model", name, force=1, ignore_permissions=True)
		doc = frappe.new_doc("BPMN Process Model")
		doc.name = name
		doc.title = name
		doc.process_id = process_id
		doc.bpmn_xml = xml
		doc.version = 1
		if implementation:
			doc.process_implementation = implementation
		doc.insert(ignore_permissions=True)
		self._models.append(name)
		return doc

	def _waiting_instance(self, implementation):
		"""A running implementation instance parked on Event_ModelDeployed's catch event."""
		self._counter += 1
		pid = f"wi5113_wait_{self._counter}"
		model = self._model(
			f"WI5113 Waiting {self._counter}", pid, _waiting_xml(pid, PROCESS_MODEL_DEPLOYED_MESSAGE)
		)
		compile_process_model(model.name)
		inst = frappe.new_doc("BPMN Process Instance")
		inst.process_model = model.name
		inst.context_doctype = "Process Implementation"
		inst.context_docname = implementation
		inst.flags.ignore_links = True
		inst.insert(ignore_permissions=True)
		inst.start()
		inst.reload()
		self._instances.append(inst.name)
		self.assertEqual(inst.status, "Active", "the fixture instance should be parked and waiting")
		return inst

	def _ba(self, stack: ExitStack, rows=None, error=None, existing=(PI_ACTIVE, PI_OTHER_ACTIVE, PI_DEPLOYED, PI_LOCAL), active=(PI_ACTIVE, PI_OTHER_ACTIVE), local=None):
		"""Patch every outside dependency of the lookup: the BA call, the credentials and the PI checks."""
		fetch = MagicMock(side_effect=error) if error else MagicMock(return_value=rows or [])
		stack.enter_context(patch(f"{LINK}._ba_creds", return_value=BA_CREDS))
		stack.enter_context(patch(f"{LINK}._fetch_ba_models", fetch))
		stack.enter_context(patch(f"{LINK}._implementation_exists", side_effect=lambda n: n in existing))
		stack.enter_context(patch(f"{LINK}._is_active_implementation", side_effect=lambda n: n in active))
		stack.enter_context(patch(f"{LINK}._get_editable_implementation_local", return_value=local))
		return fetch

	def _link(self, name):
		return frappe.db.get_value("BPMN Process Model", name, "process_implementation")

	# ── TC1 / AC1 / AC2 ─────────────────────────────────────────────────
	def test_tc1_import_of_a_new_model_sets_the_link_and_deploys_the_implementation(self):
		inst = self._waiting_instance(PI_ACTIVE)
		title = "WI5113 TC1 - v1"
		rows = [{"name": title, "process_implementation": PI_ACTIVE, "modified": "2026-11-30 16:00:00"}]
		with ExitStack() as stack:
			self._ba(stack, rows=rows)
			result = import_model(_trivial_xml("wi5113_tc1"), title=title)
		self._models.append(result["name"])

		self.assertEqual(result["action"], "created")
		self.assertEqual(result["process_implementation"], PI_ACTIVE)
		self.assertEqual(self._link(result["name"]), PI_ACTIVE)
		inst.reload()
		self.assertEqual(inst.status, "Completed", "the import compiles and deploys, which must conclude the PI")

	# ── TC3 / AC5: the backfill ──────────────────────────────────────────
	def test_tc3_backfill_fills_the_link_and_delivers_only_to_the_allow_list(self):
		inst = self._waiting_instance(PI_ACTIVE)
		model = self._model("WI5113 TC3 - v1", "wi5113_tc3", _trivial_xml("wi5113_tc3"))
		compile_process_model(model.name)  # deployed, but with no link: nobody is told
		inst.reload()
		self.assertEqual(inst.status, "Active")

		rows = [{"name": model.name, "process_implementation": PI_ACTIVE, "modified": "2026-11-30"}]
		with ExitStack() as stack:
			fetch = self._ba(stack)
			fetch.side_effect = lambda pid, creds: rows if pid == "wi5113_tc3" else []
			stack.enter_context(patch("processa.api.editability.get_instance_type", return_value="Production"))
			stack.enter_context(patch(f"{LINK}.ba_sync_enabled", return_value=True))
			stack.enter_context(patch.object(backfill, "DEPLOY_ALLOW_LIST", [PI_ACTIVE]))
			backfill.execute()

		self.assertEqual(self._link(model.name), PI_ACTIVE)
		inst.reload()
		self.assertEqual(inst.status, "Completed")

	def test_tc7_backfill_does_not_touch_an_implementation_outside_the_allow_list(self):
		inst = self._waiting_instance(PI_ACTIVE)
		model = self._model("WI5113 TC7 - v1", "wi5113_tc7", _trivial_xml("wi5113_tc7"))
		compile_process_model(model.name)
		modified_before = frappe.db.get_value("BPMN Process Model", model.name, "modified")

		rows = [{"name": model.name, "process_implementation": PI_ACTIVE, "modified": "2026-11-30"}]
		with ExitStack() as stack:
			fetch = self._ba(stack)
			fetch.side_effect = lambda pid, creds: rows if pid == "wi5113_tc7" else []
			stack.enter_context(patch("processa.api.editability.get_instance_type", return_value="Production"))
			stack.enter_context(patch(f"{LINK}.ba_sync_enabled", return_value=True))
			stack.enter_context(patch.object(backfill, "DEPLOY_ALLOW_LIST", ["SOME-OTHER-IMP"]))
			backfill.execute()
			backfill.execute()  # idempotent

		self.assertEqual(self._link(model.name), PI_ACTIVE)
		self.assertEqual(frappe.db.get_value("BPMN Process Model", model.name, "modified"), modified_before)
		inst.reload()
		self.assertEqual(inst.status, "Active", "an implementation off the allow-list must not change state")

	def test_tc7_backfill_does_nothing_off_production(self):
		model = self._model("WI5113 TC7b - v1", "wi5113_tc7b", _trivial_xml("wi5113_tc7b"))
		with ExitStack() as stack:
			fetch = self._ba(stack, rows=[{"name": model.name, "process_implementation": PI_ACTIVE}])
			stack.enter_context(patch("processa.api.editability.get_instance_type", return_value="BA"))
			stack.enter_context(patch(f"{LINK}.ba_sync_enabled", return_value=True))
			backfill.execute()
		fetch.assert_not_called()
		self.assertFalse(self._link(model.name))

	# ── TC4 / AC3: the BA site cannot be reached ─────────────────────────
	def test_tc4_import_succeeds_and_logs_when_the_ba_site_is_down(self):
		title = "WI5113 TC4 - v1"
		with ExitStack() as stack:
			self._ba(stack, error=TimeoutError("BA site timed out"))
			log_error = stack.enter_context(patch.object(frappe, "log_error"))
			result = import_model(_trivial_xml("wi5113_tc4"), title=title)
		self._models.append(result["name"])

		self.assertEqual(result["action"], "created")
		self.assertFalse(self._link(result["name"]))
		titles = [c.kwargs.get("title", "") for c in log_error.call_args_list]
		self.assertTrue(any("could not resolve Process Implementation" in t for t in titles), titles)

	def test_tc4_local_fallback_is_used_when_the_ba_site_is_down(self):
		with ExitStack() as stack:
			self._ba(stack, error=TimeoutError("BA site timed out"), local={"name": PI_LOCAL, "workflow_state": "Active"})
			stack.enter_context(patch.object(frappe, "log_error"))
			found = implementation_link.resolve_process_implementation("wi5113_tc4b", "Some Process", "T")
		self.assertEqual(found, PI_LOCAL)

	# ── TC5 / AC3: BA names a PI this site does not have ─────────────────
	def test_tc5_a_pi_missing_on_this_site_is_not_accepted(self):
		title = "WI5113 TC5 - v1"
		rows = [{"name": title, "process_implementation": "NOT-ON-THIS-SITE", "modified": "2026-11-30"}]
		with ExitStack() as stack:
			self._ba(stack, rows=rows)
			stack.enter_context(patch.object(frappe, "log_error"))
			result = import_model(_trivial_xml("wi5113_tc5"), title=title)
		self._models.append(result["name"])
		self.assertFalse(self._link(result["name"]))

	# ── TC6 / AC4: re-import ─────────────────────────────────────────────
	def test_tc6_reimport_keeps_a_link_to_an_active_pi(self):
		title = "WI5113 TC6 - v1"
		self._model(title, "wi5113_tc6", _trivial_xml("wi5113_tc6"), implementation=PI_ACTIVE)
		rows = [{"name": title, "process_implementation": PI_OTHER_ACTIVE, "modified": "2026-11-30"}]
		with ExitStack() as stack:
			fetch = self._ba(stack, rows=rows)
			result = import_model(_trivial_xml("wi5113_tc6"), title=title)
		self.assertEqual(result["action"], "updated")
		self.assertEqual(self._link(title), PI_ACTIVE)
		fetch.assert_not_called()

	def test_tc6_reimport_replaces_a_link_to_a_pi_that_is_no_longer_active(self):
		title = "WI5113 TC6b - v1"
		self._model(title, "wi5113_tc6b", _trivial_xml("wi5113_tc6b"), implementation=PI_DEPLOYED)
		rows = [{"name": title, "process_implementation": PI_OTHER_ACTIVE, "modified": "2026-11-30"}]
		with ExitStack() as stack:
			self._ba(stack, rows=rows)
			import_model(_trivial_xml("wi5113_tc6b"), title=title)
		self.assertEqual(self._link(title), PI_OTHER_ACTIVE)

	def test_tc6_reimport_fills_an_empty_link(self):
		title = "WI5113 TC6c - v1"
		self._model(title, "wi5113_tc6c", _trivial_xml("wi5113_tc6c"))
		rows = [{"name": title, "process_implementation": PI_ACTIVE, "modified": "2026-11-30"}]
		with ExitStack() as stack:
			self._ba(stack, rows=rows)
			import_model(_trivial_xml("wi5113_tc6c"), title=title)
		self.assertEqual(self._link(title), PI_ACTIVE)

	# ── which BA row wins ────────────────────────────────────────────────
	def test_the_row_named_like_the_title_wins_over_a_newer_one(self):
		rows = [
			{"name": "Other - v2", "process_implementation": PI_OTHER_ACTIVE, "modified": "2026-12-01"},
			{"name": "Mine - v1", "process_implementation": PI_ACTIVE, "modified": "2026-11-01"},
		]
		self.assertEqual(implementation_link._ba_candidates(rows, "Mine - v1")[0], PI_ACTIVE)
		self.assertEqual(implementation_link._ba_candidates(rows, "Unmatched")[0], PI_OTHER_ACTIVE)

	# ── TC8: the admin-only delivery method ──────────────────────────────
	def test_tc8_deliver_deployed_message_tells_the_waiting_implementation(self):
		inst = self._waiting_instance(PI_ACTIVE)
		model = self._model("WI5113 TC8 - v1", "wi5113_tc8", _trivial_xml("wi5113_tc8"))
		compile_process_model(model.name)
		model.db_set("process_implementation", PI_ACTIVE, update_modified=False)

		result = deliver_deployed_message(PI_ACTIVE)

		self.assertEqual(result["model"], model.name)
		self.assertEqual(result["delivered"], [inst.name])
		inst.reload()
		self.assertEqual(inst.status, "Completed")

	def test_tc8_deliver_deployed_message_is_refused_without_the_role(self):
		# frappe.only_for returns early while tests run, so check the gate is asked for the right roles
		# and that its refusal stops the method before anything is read or sent.
		with patch.object(frappe, "only_for", side_effect=frappe.PermissionError) as only_for:
			with patch("processa.processa_engine.triggers.send_process_model_deployed_message") as send:
				with self.assertRaises(frappe.PermissionError):
					deliver_deployed_message(PI_ACTIVE)
		only_for.assert_called_once_with(["System Manager", "Process Owner"])
		send.assert_not_called()
		self.assertTrue(getattr(deliver_deployed_message, "whitelisted", False))
