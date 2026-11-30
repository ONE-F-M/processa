# Copyright (c) 2026, one-fm and contributors
"""Docu can design starting records for a master or Select-option DocType.

The IR carries an optional seed_records list. processa.api.docu_seed checks it, the preview counts it and apply
creates the records that are not there yet. This patch adds the skill that explains the key and teaches the schema
writer and the intent classifier it exists. A site without the Docu records is left alone, and a second run
changes nothing.
"""

import frappe

from processa.patches.v1_0.chat_agents_post_failed_turn_error import apply_edit
from processa.patches.v1_0.seed_docu_skills import WRITER_AGENT_ID

AGENT_ID = "docu_agent"
SKILL = "doctype-seed-records"

SHAPE_OLD = (
	'  "permissions": [ ... ]                     // ONLY when the person says who may use it'
	" \u2014 load the doctype-permissions skill first; omit the key otherwise\n}"
)
SHAPE_NEW = (
	'  "permissions": [ ... ],                    // ONLY when the person says who may use it'
	" \u2014 load the doctype-permissions skill first; omit the key otherwise\n"
	'  "seed_records": [ ... ]                    // ONLY when the person asks for starting values of a master or'
	" option list - load the doctype-seed-records skill first; omit the key otherwise\n}"
)
INTENT_OLD = "Who may use a DocType is part of its design, not a separate job."
INTENT_NEW = (
	INTENT_OLD + ' Starting records for a master or option-list DocType ("add Sedan, SUV and Truck to Vehicle Type")'
	" are part of its design too."
)

SKILL_DOC = {
	"skill_name": SKILL,
	"description": (
		"How starting records are written for a master or option-list DocType: the seed_records list, "
		"which field names a record, and what to say back. Use this skill when the request asks for "
		"standard values, default records or an initial list of options. Do NOT use it when no values "
		"are mentioned; leaving seed_records out creates nothing."
	),
	"body": """# Starting records

Only include "seed_records" when the person asks for starting values ("add Sedan, SUV and Truck", "start it with the usual statuses"). Leave the key out otherwise.

## The shape
```json
"seed_records": [
  {"vehicle_type": "Sedan"},
  {"vehicle_type": "Truck", "wheel_count": 6}
]
```
One object per record, keyed by the DocType's own fieldnames. A fieldname the DocType does not have is rejected by the schema gate.

## How a record is named
Each record must carry the field that names it. Set "autoname" to "field:fieldname" for that field (see the doctype-naming skill), or to "Prompt" and give each record a "name". Any other naming rule cannot be matched, so the gate refuses the records: say so and offer a field-based name.

## Rules
- Fill every mandatory field and keep unique values distinct, or the record is refused by name.
- A Select value must be one of the field's options.
- Applying the DocType again never duplicates a record, and never changes or deletes one that exists.

Say in plain English how many records you added and which field names them.
""",
}

EDITS = (
	(WRITER_AGENT_ID, "system_prompt", SHAPE_OLD, SHAPE_NEW),
	(AGENT_ID, "intent_classifier", INTENT_OLD, INTENT_NEW),
)


def execute():
	_upsert_skill()
	for agent_id, target, old, new in EDITS:
		name = frappe.db.get_value("AI Agent Configuration", {"agent_id": agent_id}, "name")
		if name:
			_edit_prompt(frappe.get_doc("AI Agent Configuration", name), target, old, new)


def _upsert_skill() -> None:
	doc = frappe.get_doc("AI Skill", SKILL) if frappe.db.exists("AI Skill", SKILL) else frappe.new_doc("AI Skill")
	if (doc.description, doc.body, doc.status) == (SKILL_DOC["description"], SKILL_DOC["body"], "Active"):
		return
	if doc.is_new():
		doc.skill_name, doc.tier = SKILL, "Draft-Only"
	doc.description, doc.body, doc.status = SKILL_DOC["description"], SKILL_DOC["body"], "Active"
	doc.save(ignore_permissions=True)  # patch: Docu's own skill


def _edit_prompt(config, target: str, old: str, new: str) -> None:
	if target == "system_prompt":
		edited = apply_edit(config.system_prompt or "", old, new)
		if edited is not None and config.agent_id == WRITER_AGENT_ID and SKILL not in {r.skill for r in config.enabled_skills}:
			config.append("enabled_skills", {"skill": SKILL})
		if edited is None:
			return _anchor_missing(config, old)
		config.system_prompt = edited
	else:
		row = next((r for r in config.sub_prompts if r.sub_agent_id == target), None)
		edited = apply_edit(row.prompt_text or "", old, new) if row else None
		if edited is None:
			return _anchor_missing(config, old)
		row.prompt_text = edited
	config.save(ignore_permissions=True)  # patch: edits the Docu prompts


def _anchor_missing(config, anchor: str) -> None:
	frappe.log_error(
		title="docu_writes_seed_records: anchor not found",
		message=f"{config.name} does not carry '{anchor[:60]}' exactly once; it is left as it is.",
	)
