# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Docu seeds starting records once, names the record that breaks a rule, and never touches what exists."""
import json
import shutil

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.docu_seed import apply_doctype, preview_doctype, seed_violations

DT = "Docu Seed Probe"
MODULE = "Processa Engine"
APP = frappe.db.get_value("Module Def", MODULE, "app_name")


def _ir(records, **over):
	ir = {
		"doctype_name": DT,
		"app": APP,
		"module": MODULE,
		"autoname": "field:vehicle_type",
		"fields": [
			{"fieldname": "vehicle_type", "fieldtype": "Data", "label": "Vehicle Type", "reqd": 1},
			{"fieldname": "code", "fieldtype": "Data", "label": "Code", "unique": 1},
			{"fieldname": "category", "fieldtype": "Select", "label": "Category", "options": "Car\nTruck", "reqd": 1},
		],
		"seed_records": records,
	}
	ir.update(over)
	return ir


SEDAN = {"vehicle_type": "Sedan", "code": "SD", "category": "Car"}
SUV = {"vehicle_type": "SUV", "code": "SV", "category": "Car"}


class TestDocuSeedRecords(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()
		if frappe.db.exists("DocType", DT):
			frappe.delete_doc("DocType", DT, force=True, ignore_permissions=True)  # test cleanup
		frappe.db.sql_ddl(f"drop table if exists `tab{DT}`")
		shutil.rmtree(frappe.get_app_path("processa", "processa", "doctype", frappe.scrub(DT)), ignore_errors=True)

	def _apply(self, ir):
		return apply_doctype(json.dumps(ir), confirm=1)

	def _names(self):
		return sorted(frappe.get_all(DT, pluck="name"))

	def test_apply_creates_the_records_and_a_second_apply_adds_none(self):
		first = self._apply(_ir([SEDAN, SUV]))
		self.assertEqual(first["seeded"], 2)
		self.assertEqual(self._names(), ["SUV", "Sedan"])
		second = self._apply(_ir([SEDAN, SUV]))
		self.assertEqual(second["seeded"], 0)
		self.assertEqual(self._names(), ["SUV", "Sedan"])

	def test_an_existing_record_is_never_overwritten_and_a_new_one_is_added(self):
		self._apply(_ir([SEDAN]))
		changed = dict(SEDAN, code="XX")
		result = self._apply(_ir([changed, SUV]))
		self.assertEqual(result["seeded"], 1)
		self.assertEqual(frappe.db.get_value(DT, "Sedan", "code"), "SD")
		self.assertEqual(self._names(), ["SUV", "Sedan"])

	def test_a_missing_mandatory_value_is_refused_by_the_gate_and_names_the_record(self):
		bad = {"vehicle_type": "Truck", "code": "TR"}
		problems = seed_violations(_ir([SEDAN, bad]))
		self.assertIn('Seed record "Truck" is missing the required field \'category\'', problems[0])
		with self.assertRaises(frappe.ValidationError):
			self._apply(_ir([SEDAN, bad]))
		self.assertFalse(frappe.db.exists("DocType", DT))

	def test_a_unique_clash_inside_the_list_names_the_record(self):
		problems = seed_violations(_ir([SEDAN, dict(SUV, code="SD")]))
		self.assertIn('Seed record "SUV" repeats code', " ".join(problems))

	def test_a_unique_clash_with_an_existing_record_fails_by_name_and_keeps_the_rest(self):
		self._apply(_ir([SEDAN]))
		with self.assertRaises(frappe.ValidationError) as caught:
			self._apply(_ir([SEDAN, dict(SUV, code="SD")]))
		self.assertIn('Seed record "SUV"', str(caught.exception))
		self.assertEqual(self._names(), ["Sedan"])

	def test_a_value_outside_the_select_options_and_an_unknown_field_are_refused(self):
		text = " ".join(seed_violations(_ir([dict(SEDAN, category="Boat", colour="Red")])))
		self.assertIn("'Boat' is not an option of 'category'", text)
		self.assertIn("has 'colour', which is not a field", text)

	def test_a_naming_rule_that_cannot_be_matched_is_refused(self):
		problems = seed_violations(_ir([SEDAN], autoname=""))
		self.assertIn("Seed records need the DocType to be named", " ".join(problems))

	def test_the_preview_counts_new_and_existing_records(self):
		before = preview_doctype(json.dumps(_ir([SEDAN, SUV])))
		self.assertEqual((before["seed_total"], before["seed_new"], before["seed_existing"]), (2, 2, 0))
		self._apply(_ir([SEDAN]))
		after = preview_doctype(json.dumps(_ir([SEDAN, SUV])))
		self.assertEqual((after["seed_total"], after["seed_new"], after["seed_existing"]), (2, 1, 1))
		self.assertIn("2 seed record(s)", after["summary"])

	def test_the_docu_endpoints_are_routed_to_the_seed_versions(self):
		routed = frappe.get_hooks("override_whitelisted_methods")
		for method in ("preview_doctype", "apply_doctype", "approve_doctype_change"):
			self.assertEqual(routed[f"processa.api.docu.{method}"], [f"processa.api.docu_seed.{method}"])

	def test_the_preview_refuses_a_bad_record_by_name(self):
		out = preview_doctype(json.dumps(_ir([SEDAN, {"vehicle_type": "Truck"}])))
		self.assertFalse(out["valid"])
		self.assertIn('Seed record "Truck"', out["violations"][0])


class TestDocuWritesSeedRecordsPatch(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_the_writer_learns_the_key_once_and_a_second_run_changes_nothing(self):
		from processa.patches.v1_0 import docu_writes_seed_records as patch

		writer = frappe.db.get_value("AI Agent Configuration", {"agent_id": patch.WRITER_AGENT_ID}, "name")
		docu = frappe.db.get_value("AI Agent Configuration", {"agent_id": patch.AGENT_ID}, "name")
		writer_prompt = frappe.db.get_value("AI Agent Configuration", writer, "system_prompt") if writer else ""
		classifier = frappe.db.get_value(
			"AI Agent Sub Prompt", {"parent": docu, "sub_agent_id": "intent_classifier"}, "prompt_text"
		)
		if patch.SHAPE_OLD not in (writer_prompt or "") or patch.INTENT_OLD not in (classifier or ""):
			self.skipTest("this site's Docu prompts do not carry the anchors the patch edits")
		patch.execute()
		prompt = frappe.db.get_value("AI Agent Configuration", writer, "system_prompt")
		self.assertEqual(prompt.count('"seed_records": [ ... ]'), 1)
		enabled = frappe.get_all("AI Agent Enabled Skill", filters={"parent": writer}, pluck="skill")
		self.assertEqual(enabled.count(patch.SKILL), 1)
		patch.execute()
		self.assertEqual(frappe.db.get_value("AI Agent Configuration", writer, "system_prompt"), prompt)
		self.assertEqual(frappe.get_all("AI Agent Enabled Skill", filters={"parent": writer}, pluck="skill").count(patch.SKILL), 1)
