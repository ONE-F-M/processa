# Copyright (c) 2026, one-fm and contributors
# License: MIT. See license.txt
"""The LuCrusher scan lists one_fm DocTypes, what they refer to, and apps named in the request."""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import lucrusher_scan_app_filter as p
from processa.tests.library import import_script, library

FIXTURE = Path(__file__).parent / "fixtures" / "lucrusher_scan_codebase_current_ba.txt"
INSTALLED = ["frappe", "erpnext", "one_fm", "helpdesk", "processa"]
ELEMENTS = ["Raise HD Ticket", "Candidate Country Process", "Check Country", "Check Bank Account"]


def _write_doctype(root, name, app, links=(), strings=()):
	slug = name.lower().replace(" ", "_")
	folder = f"{app}/{app}/mod/doctype/{slug}"
	(root / folder).mkdir(parents=True)
	fields = [{"fieldtype": "Link", "options": link} for link in links]
	(root / folder / f"{slug}.json").write_text(json.dumps({"fields": fields}))
	(root / folder / f"{slug}.py").write_text("".join(f"X = {value!r}\n" for value in strings))
	return {
		"name": name,
		"app": app,
		"module": "Mod",
		"file": f"{folder}/{slug}.json",
		"py_file": f"{folder}/{slug}.py",
		"py_exists": True,
	}


class ScanCase(FrappeTestCase):
	def setUp(self):
		super().setUp()
		directory = tempfile.TemporaryDirectory()
		self.addCleanup(directory.cleanup)
		self.root = Path(directory.name)

	def scan(self, doctypes, elements=ELEMENTS, apps=None, page_titles=(), hooks=()):
		script, changed = p.apply_edits(FIXTURE.read_text(), p.SCRIPT_EDITS, p.MARKER)
		assert changed
		stored = {}
		document = {"pages": [{"page_title": title} for title in page_titles]}
		scope = {
			"frappe": SimpleNamespace(
				_=lambda text: text,
				db=SimpleNamespace(exists=lambda *args: True),
				log_error=lambda **kwargs: None,
				get_traceback=lambda: "",
			),
			"task_data": {"process_elements": elements, "apps": apps},
			"context_docname": "x",
			"result": {},
			"import_script": import_script,
		}
		lib = library("lucrusher_lib_codebase.py")
		index = {"doctypes": doctypes, "hooks": list(hooks), "apps_scanned": INSTALLED}
		runtime = "processa.processa_engine.agent_runtime.turn_state"
		with (
			patch.object(lib, "get_codebase_index", return_value=index),
			patch.object(lib, "get_apps_root", return_value=str(self.root)),
			patch.object(lib, "find_whitelisted_methods", return_value=[]),
			patch.object(lib, "_installed_apps", return_value=INSTALLED),
			patch(f"{runtime}.get_turn", return_value={"full_document": document}),
			patch(f"{runtime}.update_turn", side_effect=lambda _name, **kwargs: stored.update(kwargs)),
		):
			exec(script, scope)  # noqa: S102 - the patched script text under test
		return stored["full_scan"]

	def names(self, scan):
		return [d["doctype"] for d in scan["matched_doctypes"]]


class TestScanAppFilter(ScanCase):
	def test_score_only_matches_are_dropped_and_referenced_ones_stay_after_one_fm(self):
		doctypes = [
			_write_doctype(self.root, "HD Ticket", "helpdesk"),
			_write_doctype(self.root, "Country", "frappe"),
			_write_doctype(self.root, "Bank Account", "erpnext"),
			_write_doctype(self.root, "Candidate Country Process", "one_fm", links=["Country"]),
		]
		hook = {
			"hook_type": "doc_events",
			"doctype": "HD Ticket",
			"event": "on_update",
			"method": "helpdesk.x.run",
			"app": "helpdesk",
		}
		scan = self.scan(doctypes, hooks=[hook])
		self.assertEqual(self.names(scan), ["Candidate Country Process", "Country"])
		country = scan["matched_doctypes"][1]
		self.assertEqual(country["referenced_by"], ["Candidate Country Process"])
		self.assertEqual(country["score"], 1.0)
		self.assertIn("referenced by Candidate Country Process", country["reason"])
		self.assertEqual(scan["hooks_found"], [])
		self.assertEqual(scan["counts"]["doctypes"], 2)

	def test_a_name_string_in_the_controller_counts_as_a_reference(self):
		doctypes = [
			_write_doctype(self.root, "Bank Account", "erpnext"),
			_write_doctype(self.root, "Candidate Country Process", "one_fm", strings=["Bank Account"]),
		]
		self.assertEqual(self.names(self.scan(doctypes)), ["Candidate Country Process", "Bank Account"])

	def test_a_requested_app_is_listed_and_an_unknown_one_is_reported(self):
		doctypes = [_write_doctype(self.root, "HD Ticket", "helpdesk")]
		self.assertEqual(self.names(self.scan(doctypes)), [])
		scan = self.scan(doctypes, apps=["Helpdesk", "nope"])
		self.assertEqual(self.names(scan), ["HD Ticket"])
		self.assertIn("Not an installed app: nope.", scan["summary"])

	def test_everything_filtered_out_says_no_one_fm_doctype_matched(self):
		scan = self.scan([_write_doctype(self.root, "HD Ticket", "helpdesk")])
		self.assertEqual(scan["no_match_reason"], "No one_fm DocType matched.")
		self.assertIn("No one_fm DocType matched.", scan["summary"])

	def test_nothing_matching_at_all_also_says_what_to_check(self):
		scan = self.scan([], elements=["Archive Permit"])
		self.assertTrue(scan["no_match_reason"].startswith("No one_fm DocType matched. 0 DocTypes matched"))

	def test_a_page_title_naming_a_one_fm_doctype_is_still_scanned(self):
		doctypes = [_write_doctype(self.root, "Candidate Country Process", "one_fm")]
		scan = self.scan(doctypes, page_titles=["Candidate Country Process", "Check Country"])
		self.assertEqual(self.names(scan), ["Candidate Country Process"])
		self.assertEqual(scan["skipped_page_titles"], ["Check Country"])


class TestAppFilterPatch(FrappeTestCase):
	def test_the_script_takes_the_edit_once(self):
		updated, changed = p.apply_edits(FIXTURE.read_text(), p.SCRIPT_EDITS, p.MARKER)
		self.assertTrue(changed)
		compile(updated, "scan", "exec")
		self.assertEqual(p.apply_edits(updated, p.SCRIPT_EDITS, p.MARKER), (updated, False))

	def test_a_moved_anchor_leaves_the_script_alone(self):
		self.assertEqual(p.apply_edits("result = 1\n", p.SCRIPT_EDITS, p.MARKER), ("result = 1\n", False))

	def test_the_map_gains_the_apps_input_once(self):
		params = "{&quot;properties&quot;: {&quot;process_elements&quot;: {&quot;type&quot;: &quot;array&quot;}}}"
		xml = f'<bpmn:scriptTask id="{p.TASK_ID}" name="x" spiffworkflow:aiToolParams="{params}">'
		updated = p.with_apps_input(xml)
		self.assertIn("&quot;apps&quot;", updated)
		self.assertIn("&quot;process_elements&quot;", updated)
		self.assertEqual(p.with_apps_input(updated), updated)

	def test_the_prompt_gains_the_rule_once(self):
		prompt = p.with_app_rule("You are LuCrusher.")
		self.assertIn("No one_fm DocType matched", prompt)
		self.assertEqual(p.with_app_rule(prompt), prompt)


class TestAppFilterExecute(FrappeTestCase):
	SCRIPT_NAME = "LuCrusher Test App Filter Scan"
	PROCESS = "LuCrusher App Filter Test"

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)
		for target in ("processa.processa_engine.triggers.on_doc_event", "processa.api.deploy.compile_process_model"):
			patcher = patch(target)
			patcher.start()
			self.addCleanup(patcher.stop)
		if not frappe.db.exists("Process", self.PROCESS):
			frappe.get_doc(
				{"doctype": "Process", "process_name": self.PROCESS, "description": "x", "process_owner": "Administrator"}
			).insert()
		for doctype, name in (("Server Script", self.SCRIPT_NAME), ("BPMN Process Model", p.MODEL_NAME)):
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name, force=True)

	def install(self, script):
		frappe.get_doc(
			{
				"doctype": "Server Script",
				"name": self.SCRIPT_NAME,
				"script_type": "API",
				"api_method": frappe.scrub(self.SCRIPT_NAME),
				"script": script,
			}
		).db_insert()
		params = "{&quot;properties&quot;: {&quot;process_elements&quot;: {&quot;type&quot;: &quot;array&quot;}}}"
		xml = (
			'<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
			'xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core"><bpmn:process id="t">'
			f'<bpmn:scriptTask id="{p.TASK_ID}" name="x" spiffworkflow:serverScript="{self.SCRIPT_NAME}" '
			f'spiffworkflow:aiToolParams="{params}" /></bpmn:process></bpmn:definitions>'
		)
		frappe.get_doc(
			{
				"doctype": "BPMN Process Model",
				"name": p.MODEL_NAME,
				"title": p.MODEL_NAME,
				"process_id": "t",
				"version": 1,
				"bpmn_xml": xml,
				"process_name": self.PROCESS,
			}
		).db_insert()

	def test_a_second_run_changes_nothing(self):
		self.install(FIXTURE.read_text())
		p.execute()
		first = frappe.db.get_value("Server Script", self.SCRIPT_NAME, "script")
		p.execute()
		self.assertEqual(frappe.db.get_value("Server Script", self.SCRIPT_NAME, "script"), first)
		self.assertIn(p.MARKER, first)
		self.assertIn("def filter_by_app(", frappe.db.get_value("Server Script", p.LIBRARY, "script"))
		xml = frappe.db.get_value("BPMN Process Model", p.MODEL_NAME, "bpmn_xml")
		self.assertEqual(xml.count("&quot;apps&quot;"), 1)
		self.assertTrue(
			frappe.db.exists("Script Approval Request", {"process_name": self.PROCESS, "reason": p.REASON})
		)

	def test_a_moved_script_keeps_the_map_and_is_logged(self):
		self.install("result = 1\n")
		with patch.object(frappe, "log_error") as log_error:
			p.execute()
		log_error.assert_called_once()
		self.assertNotIn("&quot;apps&quot;", frappe.db.get_value("BPMN Process Model", p.MODEL_NAME, "bpmn_xml"))
