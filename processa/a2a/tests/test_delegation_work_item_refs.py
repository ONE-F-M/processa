# Copyright (c) 2026, one-fm and contributors
"""A delegation carries the Work Item and pull request it is about, and the
specialists may read that Work Item as their own identity."""

from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security import identity
from processa.a2a import local
from processa.a2a import client_ops as ops
from processa.patches.v1_0 import add_work_item_refs_to_a2a_connector as fields_patch
from processa.patches.v1_0 import grant_specialists_work_item_read as roles_patch


class TestRequestPayload(FrappeTestCase):
	def test_references_ride_alongside_the_instruction(self):
		self.assertEqual(
			local.request_payload("Fix it.", "WI-000001", "https://github.com/o/r/pull/9"),
			{"instruction": "Fix it.", "work_item": "WI-000001", "pull_request": "https://github.com/o/r/pull/9"},
		)

	def test_absent_references_are_not_written_as_nulls(self):
		self.assertEqual(local.request_payload("Fix it."), {"instruction": "Fix it."})


class TestWorkItemRefs(FrappeTestCase):
	def _row(self, **values):
		return patch.object(frappe.db, "get_value", return_value=frappe._dict(values))

	def test_the_callers_work_item_wins_over_whatever_the_model_typed(self):
		instance = frappe._dict(context_doctype="Work Item", context_docname="WI-000042")
		with self._row(pr_link="https://github.com/o/r/pull/7", target_app="processa", git_branch="staging"):
			refs = ops._work_item_refs(instance, {"work_item": "WI-999999", "target_app": "one_fm", "git_branch": "master"})
		self.assertEqual(refs, {
			"work_item": "WI-000042", "pull_request": "https://github.com/o/r/pull/7",
			"target_app": "processa", "git_branch": "staging",
		})

	def test_params_stand_in_when_the_caller_has_no_work_item(self):
		instance = frappe._dict(context_doctype="A2A Task", context_docname="A2A-1")
		refs = ops._work_item_refs(instance, {"work_item": " WI-000005 ", "pull_request": "", "target_app": "one_fm", "git_branch": " version-15 "})
		self.assertEqual(refs, {"work_item": "WI-000005", "pull_request": None, "target_app": "one_fm", "git_branch": "version-15"})
		self.assertEqual(ops._work_item_refs(None, {}), {"work_item": None, "pull_request": None, "target_app": None, "git_branch": None})

	def test_an_empty_pr_link_rendered_as_the_word_none_is_not_a_pull_request(self):
		# The shape passes {{ doc.pr_link }}; Jinja writes an empty field as "None".
		instance = frappe._dict(context_doctype="Work Item", context_docname="WI-000042")
		with self._row(pr_link=None, target_app=None, git_branch=None):
			refs = ops._work_item_refs(instance, {"pull_request": "None", "target_app": "None", "git_branch": "None"})
		self.assertEqual(refs["pull_request"], None)
		self.assertEqual((refs["target_app"], refs["git_branch"]), (None, None))

	def test_empty_app_and_branch_on_the_work_item_are_left_out(self):
		"""target_app and git_branch are only client-mandatory on the Work Item, so a
		programmatic insert can leave them blank. Then the payload must not carry
		them at all — the specialist keeps its own fallback rules."""
		instance = frappe._dict(context_doctype="Work Item", context_docname="WI-000042")
		with self._row(pr_link=None, target_app="", git_branch=" "):
			refs = ops._work_item_refs(instance, {})
		extra = {k: refs[k] for k in ("target_app", "git_branch") if refs.get(k)}
		self.assertEqual(extra, {})


class TestMissingAppRefusal(FrappeTestCase):
	def setUp(self):
		self._prev = getattr(frappe.flags, "eval_origin", None)
		frappe.flags.eval_origin = None

	def tearDown(self):
		frappe.flags.eval_origin = self._prev

	def _call(self, missing_error):
		refs = {"work_item": None, "pull_request": None, "target_app": "press", "git_branch": "staging"}
		with patch.object(ops.local, "delegate", side_effect=RuntimeError("reached")) as delegate, patch.object(
			ops, "_work_item_refs", return_value=refs
		), patch.object(ops.sandbox_apps, "missing_app_error", return_value=missing_error), patch.object(
			ops, "_delegating_agent", return_value=None
		), patch.object(ops, "_parent_task", return_value=None):
			try:
				out = ops.delegate_to_local_agent(
					{"agent": "Dev Agent", "instruction": "add a validation"}, {"instance": None, "task": None}
				)
			except RuntimeError:
				out = None
		return out, delegate

	def test_an_app_the_sandbox_lacks_is_refused_before_anything_starts(self):
		out, delegate = self._call("'press' is not an app the sandbox has.")
		delegate.assert_not_called()
		self.assertEqual(out["state"], "not-started")
		self.assertEqual(out["reason"], "app-not-in-sandbox")
		self.assertIn("press", out["text"])
		self.assertIn("Hand the Work Item back", out["text"])

	def test_a_reported_app_goes_ahead(self):
		out, delegate = self._call(None)
		delegate.assert_called_once()
		self.assertIsNone(out)


class TestConnectorFieldsPatch(FrappeTestCase):
	def test_fields_are_added_once_and_the_override_fields_stay_last(self):
		if not frappe.db.exists("BPMN Connector Operation", fields_patch.OPERATION):
			self.skipTest("a2a connector not on this site")
		fields_patch.execute()
		fields_patch.execute()
		names = [r.field_name for r in frappe.get_doc("BPMN Connector Operation", fields_patch.OPERATION).fields]
		self.assertEqual(names.count("work_item"), 1)
		self.assertEqual(names.count("pull_request"), 1)
		self.assertEqual(names[-2:], ["required_capability", "timeout_minutes"])


class TestGrantSpecialistsRead(FrappeTestCase):
	def test_every_specialist_gets_an_identity_that_can_read_a_work_item(self):
		for agent in roles_patch.AGENTS:
			if not frappe.db.exists("AI Agent Configuration", agent):
				self.skipTest(f"{agent} is not on this site")
		roles_patch.execute()
		roles_patch.execute()  # idempotent
		wi = frappe.get_all("Work Item", pluck="name", limit=1)
		for agent in roles_patch.AGENTS:
			doc = frappe.get_doc("AI Agent Configuration", agent)
			self.assertEqual([r.role for r in doc.agent_roles].count(roles_patch.ROLE), 1, agent)
			user = identity.user_for(agent)
			self.assertTrue(user and frappe.db.exists("User", user), f"{agent} has no identity")
			self.assertIn(roles_patch.ROLE, frappe.get_roles(user), agent)
			if wi:
				self.assertTrue(frappe.has_permission("Work Item", "read", doc=wi[0], user=user), agent)
