"""Docu's baseline suite gains the case that adds a dropdown with a default value next to an existing field.

The case runs on a probe DocType that keeps the result between runs, so its check also accepts the reply a repeat
run gives. Idempotent by suite and case title.
"""

import frappe

from processa.patches.v1_0.seed_docu_baseline_cases import (
	AGENT_ID,
	DESIGNS_NOTHING,
	IN_ORDER,
	PROPERTY_TRACE,
	_regex,
	_suite,
	upsert_case,
)

DEFAULT_PROBE = "Docu Eval Default Probe"
NOT_JUST_DONE = _regex(r"^(?![\s\S]*Done\.?\s*$)")

CASES = [
	{
		"title": "A dropdown added with a default says the default was set",
		"prompt": (
			"Add a dropdown called Urgency next to Request Type with the choices Normal and Urgent, "
			"and have it default to Normal."
		),
		"context": {"doctype": DEFAULT_PROBE},
		"trace": PROPERTY_TRACE,
		"assertions": [
			IN_ORDER,
			DESIGNS_NOTHING,
			NOT_JUST_DONE,
			_regex(r"Urgency now defaults to Normal|Urgency is already on the form"),
		],
	},
]


def execute():
	agent, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	if not agent or not process_model:
		return

	_ensure_default_probe()
	suite = _suite(agent, process_model)
	for spec in CASES:
		upsert_case(suite, process_model, spec)


def _ensure_default_probe() -> None:
	"""A custom DocType with a Request Type field for the dropdown to sit next to."""
	if frappe.db.exists("DocType", DEFAULT_PROBE):
		return
	frappe.get_doc(
		{
			"doctype": "DocType",
			"name": DEFAULT_PROBE,
			"module": "Processa Engine",
			"custom": 1,
			"fields": [
				{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
				{"fieldname": "request_type", "fieldtype": "Data", "label": "Request Type"},
			],
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
		}
	).insert(ignore_permissions=True)  # patch seeds an eval probe with no user session
