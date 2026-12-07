"""The Dev, Frontend and Mobile App agents get a run_command tool for yarn install, build and lint, and their prompts say when to use it."""

import html
import json
import re

import frappe

from processa.patches.v1_0.prompt_block import with_block

MAPS = ("Dev Agent v1", "Frontend Agent v1", "Mobile App Agent v1")
AGENTS = ("Dev Agent", "Frontend Agent", "Mobile App Agent")
COMMANDS = ["yarn_install", "yarn_install_check", "yarn_build", "yarn_lint"]
DOCUMENTATION = (
	"Run one allowed yarn command in a folder of the target app: yarn_install, yarn_install_check (the lockfile check), "
	"yarn_build or yarn_lint. A rewritten yarn.lock is committed for you. Returns exit_code, timed_out, the last output lines, "
	"and for yarn_lint the problems with file and line. Takes minutes; you park here until it answers."
)

RULES = """\
Running yarn:
- After you change a package.json, call run_command with yarn_install and the folder that holds it, then yarn_install_check.
- Before open_pull_request on a frontend change, call run_command with yarn_lint and fix each problem, then yarn_build. Edit nothing after the build.
- A failed command gives its exit code and last output lines. Read them and fix the cause.
"""

_TASK = re.compile(r'<((?:\w+:)?)serviceTask id="run_tests".*?</\1serviceTask>', re.S)
_SHAPE = re.compile(r'<bpmndi:BPMNShape id="[^"]*" bpmnElement="run_tests">.*?</bpmndi:BPMNShape>', re.S)
_Y = re.compile(r'y="(\d+)"')


def execute():
	from processa.api.deploy import compile_process_model

	for name in MAPS:
		if not frappe.db.exists("BPMN Process Model", name):
			continue
		model = frappe.get_doc("BPMN Process Model", name)
		xml = with_run_command(model.bpmn_xml or "")
		if xml != model.bpmn_xml:
			model.bpmn_xml = xml
			model.save(ignore_permissions=True)  # a patch, run by migrate with no user
			compile_process_model(name)
	for name in AGENTS:
		if not frappe.db.exists("AI Agent Configuration", name):
			continue
		doc = frappe.get_doc("AI Agent Configuration", name)
		prompt = with_block(doc.system_prompt, RULES)
		if prompt != doc.system_prompt:
			doc.system_prompt = prompt
			doc.save(ignore_permissions=True)  # a patch, run by migrate with no user


def with_run_command(xml: str) -> str:
	"""The map with a run_command tool beside its run_tests tool; unchanged when it has one already or has no run_tests."""
	task, shape = _TASK.search(xml), _SHAPE.search(xml)
	if 'id="run_command"' in xml or not (task and shape):
		return xml
	new_task = task.group(0).replace('id="run_tests"', 'id="run_command"', 1)
	new_task = new_task.replace('name="Run the test suite"', 'name="Run an allowed command"', 1)
	new_task = new_task.replace('operation="run_tests"', 'operation="run_command"', 1)
	new_task = _edit_attribute(new_task, "connectorParams", _with_command_params)
	new_task = _edit_attribute(new_task, "aiToolParams", _with_command_tool_params)
	new_task = re.sub(
		r"(<(?:\w+:)?documentation>).*?(</(?:\w+:)?documentation>)", lambda m: m.group(1) + DOCUMENTATION + m.group(2), new_task, count=1, flags=re.S
	)
	new_shape = shape.group(0).replace('bpmnElement="run_tests"', 'bpmnElement="run_command"', 1)
	new_shape = re.sub(r'BPMNShape id="[^"]*"', 'BPMNShape id="di_run_command"', new_shape, count=1)
	new_shape = _Y.sub(lambda m: f'y="{int(m.group(1)) + 100}"', new_shape, count=1)
	xml = xml[: task.end()] + "\n      " + new_task + xml[task.end() :]
	shape = _SHAPE.search(xml)
	return xml[: shape.end()] + "\n      " + new_shape + xml[shape.end() :]


def _edit_attribute(element: str, attribute: str, change) -> str:
	pattern = re.compile(r'(\w+:' + attribute + r'=")([^"]*)(")')
	match = pattern.search(element)
	value = json.loads(html.unescape(match.group(2)))
	escaped = html.escape(json.dumps(change(value), ensure_ascii=False), quote=True).replace("&#x27;", "'")
	return element[: match.start(2)] + escaped + element[match.end(2) :]


def _with_command_params(params: dict) -> dict:
	return {**params, "command": "{{ task_data.command }}", "path": "{{ task_data.path }}"}


def _with_command_tool_params(params: dict) -> dict:
	properties = {
		**params["properties"],
		"command": {"type": "string", "enum": COMMANDS, "description": "The command to run. Anything else is refused."},
		"path": {"type": "string", "description": "Repo-relative folder that holds package.json, such as spiff. Blank for the app root."},
	}
	return {**params, "properties": properties, "required": [*params["required"], "command"]}
