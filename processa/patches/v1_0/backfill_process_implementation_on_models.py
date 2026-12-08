# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Production models imported from the BA site arrived without their Process Implementation, so a
deployment could not tell the implementation to move to Deployed.

Step A fills the empty links, using the same lookup an import now uses. It runs only on a Production
instance with BA sync on, and writes with update_modified=False so no model looks edited.
Step B sends the deployed message to the allow-listed implementations whose model is already deployed.
Running it twice changes nothing: Step A only touches empty links, and an implementation that already
moved to Deployed has no waiting instance left, so Step B delivers to nobody.
"""

from __future__ import annotations

import frappe

from processa.api import editability
from processa.processa_engine.maps import implementation_link

# Implementations stuck in Active whose model was deployed before the link existed. Nothing else is told.
DEPLOY_ALLOW_LIST = ["PBR-IMP-2026-11-0130"]
# After this many BA failures in a row the rest of Step A uses the local lookup only.
MAX_BA_FAILURES_IN_A_ROW = 3


def execute():
	if editability.get_instance_type() != "Production" or not implementation_link.ba_sync_enabled():
		return

	filled, still_empty = _fill_empty_links()
	told = _deliver_to_allow_list()

	frappe.logger().info(
		f"backfill_process_implementation_on_models: filled {filled}, left empty {still_empty}, "
		f"deployed message caught by {told}"
	)
	frappe.log_error(
		title="Backfill process_implementation on models: summary",
		message=(
			f"Models filled: {filled}\nModels left empty: {still_empty}\n"
			f"Deployed message caught by: {told}"
		),
	)


def _fill_empty_links() -> tuple[int, int]:
	models = [
		row
		for row in frappe.get_all(
			"BPMN Process Model",
			fields=["name", "title", "process_id", "process_name", "process_implementation"],
		)
		if not row.process_implementation
	]
	filled = 0
	stats: dict = {}
	failures_in_a_row = 0
	use_ba = True
	for model in models:
		before = stats.get("ba_unreachable", 0)
		implementation = implementation_link.resolve_process_implementation(
			model.process_id,
			model.process_name,
			model.title or model.name,
			log_miss=False,
			stats=stats,
			use_ba=use_ba,
		)
		failures_in_a_row = failures_in_a_row + 1 if stats.get("ba_unreachable", 0) > before else 0
		if failures_in_a_row >= MAX_BA_FAILURES_IN_A_ROW:
			use_ba = False
		if not implementation:
			continue
		frappe.db.set_value(
			"BPMN Process Model",
			model.name,
			"process_implementation",
			implementation,
			update_modified=False,
		)
		filled += 1
	return filled, len(models) - filled


def _deliver_to_allow_list() -> list:
	from processa.processa_engine.triggers import send_process_model_deployed_message

	caught = []
	for implementation in DEPLOY_ALLOW_LIST:
		names = frappe.get_all(
			"BPMN Process Model",
			filters={
				"process_implementation": implementation,
				"is_active": 1,
				"deployed_at": ["is", "set"],
			},
			pluck="name",
			order_by="deployed_at desc",
			limit_page_length=1,
		)
		if not names:
			continue
		model = frappe.get_doc("BPMN Process Model", names[0])
		caught.extend(send_process_model_deployed_message(model))
	return caught
