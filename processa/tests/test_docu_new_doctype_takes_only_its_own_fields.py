# Copyright (c) 2026, one-fm and contributors
"""A result under a new name keeps nothing of the open DocType; an edit still merges with it."""

import json
from textwrap import dedent
from types import ModuleType, SimpleNamespace
from unittest.mock import patch as mock

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu import apply_doctype
from processa.patches.v1_0 import docu_new_doctype_takes_only_its_own_fields as patch
from processa.processa_engine.agent_runtime.turn_state import clear_turn, get_turn, set_turn
from processa.tests.site_scripts import as_deployed

REVIEW = "Docu%Tool Review Schema"
FINALIZE = "Docu%Tool Finalize v2"
OPEN, NEW, CONV = "Lead", "Zz Docu New DocType Probe", "_test_docu_new_doctype"
LABELS = ["First Name", "Last Name", "Mobile No", "Email Id", "Company Name", "City", "Country", "Source", "Notes"]
LAYOUT = ("Section Break", "Column Break")


def run(name: str, opened: str = "Lead") -> tuple:
	"""The baseline, open DocType and turn updates the patched review step is left with."""
	updates = []
	scope = {
		"turn": {"doctype": opened},
		"candidate": {"doctype_name": name},
		"context_docname": "CONV",
		"_baseline": {"fields": [{"fieldname": "first_name"}]},
		"_existing_fieldnames": {"first_name"},
		"update_turn": lambda conversation, **values: updates.append(values),
	}
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(dedent(patch.REVIEW_NEW), scope)
	return scope["_baseline"], scope["_target_dt"], scope["_existing_fieldnames"], updates


class TestDocuNewDocTypeTakesOnlyItsOwnFields(FrappeTestCase):
	def test_a_new_name_drops_the_open_doctype(self):
		self.assertEqual(run("Lead V2"), (None, "", set(), [{"intent": "CREATE"}]))

	def test_an_edit_keeps_the_open_doctype_as_its_baseline(self):
		for name in ("Lead", "lead ", ""):
			baseline, opened, fieldnames, updates = run(name)
			self.assertEqual((opened, fieldnames, updates), ("Lead", {"first_name"}, []), name)
			self.assertTrue(baseline, name)


def script(pattern: str) -> str:
	return frappe.db.get_value("Server Script", {"name": ["like", pattern]}, "script") or ""


def library(name: str) -> ModuleType:
	module = ModuleType("docu_library")
	module.__dict__["frappe"] = frappe
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
	exec(frappe.db.get_value("Server Script", name, "script"), module.__dict__)
	return module


class Approve:
	async def complete(self, **kwargs):
		return SimpleNamespace(text=json.dumps({"approved": True}))


def listed_fields() -> list:
	fields = [{"fieldname": frappe.scrub(label), "label": label, "fieldtype": "Data"} for label in LABELS]
	breaks = [{"fieldname": "main", "fieldtype": "Section Break", "label": "Main"}]
	return breaks + fields[:5] + [{"fieldname": "right", "fieldtype": "Column Break"}] + fields[5:]


def turn(name: str, fields: list) -> dict:
	"""The output of the site's own review and finalize scripts for a drafted result, with Lead open."""
	draft = {"doctype_name": name, "module": "Processa Engine", "fields": fields}
	current = library("Docu: Lib Schema").read_doctype_definition(OPEN)
	set_turn(CONV, {"user_text": f"Create {name}", "doctype": OPEN, "intent": "MODIFY", "current_ir": current,
		"draft_ir": draft, "draft_text": json.dumps(draft), "final_text": "Done."})
	adapter = "processa.processa_engine.agent_runtime.llm_factory.get_llm_adapter_from_settings"
	scope = {"frappe": frappe, "context_docname": CONV, "result": {}, "bpmn_id": "test", "import_script": library}
	try:
		with mock(adapter, return_value=Approve()):
			for pattern in (REVIEW, FINALIZE):
				# nosemgrep: frappe-semgrep-rules.rules.security.frappe-codeinjection-eval
				exec(as_deployed(script(pattern)), dict(scope))
		return get_turn(CONV)["output"]
	finally:
		clear_turn(CONV)


class TestDocuNewDocTypeAcceptance(FrappeTestCase):
	"""Runs on a site whose Docu scripts carry the patch; the model's answers are stubbed."""

	def setUp(self):
		if "_new_name" not in script(REVIEW) or not frappe.db.exists("DocType", OPEN):
			self.skipTest("this site has no patched Docu map, or no Lead DocType")

	def test_the_proposal_has_only_the_listed_fields_and_their_layout(self):
		out = turn(NEW, listed_fields())
		labels = [f["label"] for f in out["doctype_ir"]["fields"] if f["fieldtype"] not in LAYOUT]
		self.assertEqual((out["intent"], labels, len(out["doctype_ir"]["fields"])), ("CREATE", LABELS, 11))
		self.assertIsNone(out["diff"])
		self.assertNotIn("I kept", out["response"])

	def test_the_saved_doctype_has_its_own_series_and_permissions(self):
		ir = {**turn(NEW, listed_fields())["doctype_ir"], "app": "processa"}
		self.addCleanup(self.delete_probe)
		with mock.dict(frappe.local.conf, {"developer_mode": 0}):
			self.assertEqual(apply_doctype(json.dumps(ir))["status"], "applied")
		meta = frappe.get_meta(NEW, cached=False)
		self.assertEqual(len([f for f in meta.fields if f.fieldtype not in LAYOUT]), len(LABELS))
		self.assertFalse(meta.autoname)
		self.assertEqual([p.role for p in meta.permissions], ["System Manager"])

	def test_an_edit_keeps_the_fields_it_did_not_mention(self):
		before = [f["fieldname"] for f in library("Docu: Lib Schema").read_doctype_definition(OPEN)["fields"]]
		out = turn(OPEN, [{"fieldname": "probe_note", "label": "Probe Note", "fieldtype": "Data"}])
		after = [f["fieldname"] for f in out["doctype_ir"]["fields"]]
		self.assertEqual(out["intent"], "MODIFY")
		self.assertEqual(set(before) - set(after), set())
		self.assertIn("probe_note", after)

	def delete_probe(self):
		if frappe.db.exists("DocType", NEW):
			frappe.delete_doc("DocType", NEW, force=True, ignore_permissions=True)
			frappe.db.commit()
