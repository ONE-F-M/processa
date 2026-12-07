"""The agent_sandbox connector gets the run_command operation the coding agent maps call."""

import frappe

from processa.processa_connectors.seed import import_operation
from processa.patches.v1_0.add_agent_sandbox_run_tests_and_pull_request_operations import (
	CONNECTOR,
	HANDLER,
	OPERATIONS as RUN_TESTS_OPERATIONS,
)

# run_tests takes only the fields every sandbox operation shares.
SHARED_FIELDS = RUN_TESTS_OPERATIONS[0]["fields"]

OPERATIONS = [
	{
		"value": "run_command",
		"label": "Run an allowed command",
		"description": (
			"Run one allowed yarn command in a folder of the target app: yarn_install, yarn_install_check, yarn_build or yarn_lint. "
			"A rewritten yarn.lock is committed to the working branch. Parks until the sandbox answers."
		),
		"executionType": "Python Handler",
		"handlerPath": HANDLER,
		"output": {
			"run": "The Agent Sandbox Run record tracking this dispatch",
			"state": "Final state: completed or failed",
			"result": "exit_code, timed_out, the last output lines, and lint problems for yarn_lint",
		},
		"fields": [
			*SHARED_FIELDS,
			{
				"name": "command",
				"label": "Command",
				"type": "String",
				"required": True,
				"help": "One of yarn_install, yarn_install_check, yarn_build, yarn_lint. Anything else is refused.",
			},
			{
				"name": "path",
				"label": "Folder",
				"type": "String",
				"required": False,
				"help": "Repo-relative folder that holds package.json, such as spiff. Blank for the app root.",
			},
		],
	},
]


def execute():
	if not frappe.db.exists("BPMN Connector", CONNECTOR):
		return
	for idx, operation in enumerate(OPERATIONS, start=13):
		import_operation(CONNECTOR, operation, idx)
