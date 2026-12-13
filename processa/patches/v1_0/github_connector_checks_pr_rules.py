"""The github connector gets check_pr_rules, and post_pr_comment its rule_checks field, on a site that already has the connector."""

import frappe

from processa.patches.v1_0.seed_github_connector import GITHUB_CONNECTOR
from processa.processa_connectors.seed import import_operation

CHANGED = ("post_pr_comment", "check_pr_rules")


def execute():
	if not frappe.db.exists("BPMN Connector", "github"):
		return
	for idx, operation in enumerate(GITHUB_CONNECTOR["operations"], start=1):
		if operation["value"] in CHANGED:
			import_operation("github", operation, idx, overwrite=True)
