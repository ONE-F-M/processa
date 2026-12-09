"""The github connector gets the repository read operations (get_repo, get_readme, get_tree, get_file, list_releases) on a site that already has it."""

import frappe

from processa.patches.v1_0.seed_github_connector import HTTP_OPERATIONS, REPO_READ_OPERATIONS
from processa.processa_connectors.seed import import_operation


def execute():
	if not frappe.db.exists("BPMN Connector", "github"):
		return
	first = len(HTTP_OPERATIONS) + 2
	for idx, operation in enumerate(REPO_READ_OPERATIONS, start=first):
		import_operation("github", operation, idx)
