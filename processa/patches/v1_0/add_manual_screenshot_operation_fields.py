"""Fill branded template gains the screenshots setting, and prepare_site can serve a run that has no pull request."""

import frappe

from processa.patches.v1_0 import add_agent_sandbox_test_site_operations as test_site
from processa.patches.v1_0.seed_google_connectors import GOOGLE_CONNECTORS
from processa.processa_connectors.seed import import_operation


def execute():
	docs = next(manifest for manifest in GOOGLE_CONNECTORS if manifest["connectorId"] == "google_docs")
	wanted = (
		("google_docs", docs["operations"], "fillBrandedTemplate"),
		(test_site.CONNECTOR, test_site.OPERATIONS, "prepare_site"),
	)
	for connector, operations, operation_id in wanted:
		order = frappe.db.get_value(
			"BPMN Connector Operation", {"connector": connector, "operation_id": operation_id}, "sort_order"
		)
		if order is None:
			continue
		operation = next(op for op in operations if op["value"] == operation_id)
		import_operation(connector, operation, order, overwrite=True)
