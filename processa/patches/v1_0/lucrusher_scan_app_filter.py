# Copyright (c) 2026, one-fm and contributors
"""The LuCrusher codebase scan lists one_fm DocTypes, what they refer to, and any app named in the request.

The library gets the filter, the scan script and its map input are edited, and the prompt learns the apps input.
A site without the LuCrusher map, or whose scan script has moved, keeps its script; a second run changes nothing.
"""

import html
import json
import re

import frappe

from processa.patches.v1_0.logix_helpers_move_to_libraries import (
	DATA,
	_approve,
	_ensure_library,
	task_scripts,
)
from processa.patches.v1_0.lucrusher_scan_counts_and_matching import apply_edits

MODEL_NAME = "LuCrusher \u2013 Migration Agent"
LIBRARY = "LuCrusher: Lib Codebase"
AGENT_ID = "lucrusher_agent"
TASK_ID = "scan_codebase_for_process"
APPROVED_TASKS = (TASK_ID, "read_doctype_logic", "lib_codebase")
REASON = "LuCrusher codebase scan lists one_fm DocTypes and what they refer to."
MARKER = "_codebase.filter_by_app("

SCRIPT_EDITS = (
	(
		"def _lucrusher_scan_codebase(frappe, process_elements, page_titles):\n",
		"def _lucrusher_scan_codebase(frappe, process_elements, page_titles, requested_apps=None):\n",
	),
	(
		"        lines.append(counts_line)\n",
		"        lines.append(counts_line)\n"
		"        if _lcr_unknown_apps:\n"
		'            lines.append(frappe._("Not an installed app: {0}.").format(", ".join(_lcr_unknown_apps)))\n',
	),
	(
		"    elements, skipped_pages = _lucrusher_split_page_titles(elements, page_titles, _normalize_text)\n",
		"    _lcr_apps, _lcr_unknown_apps = _codebase.scan_apps(requested_apps)\n"
		"    page_titles = _codebase.titles_that_are_not_doctypes(page_titles, _lcr_apps)\n"
		"    elements, skipped_pages = _lucrusher_split_page_titles(elements, page_titles, _normalize_text)\n",
	),
	(
		"    _lcr_all_doctypes = matched_doctypes\n",
		'    _lcr_matched_names = set(d["doctype"].lower() for d in matched_doctypes)\n'
		"    matched_doctypes = _codebase.filter_by_app(matched_doctypes, _lcr_apps)\n"
		'    matched_dt_names = set(d["doctype"].lower() for d in matched_doctypes)\n'
		"    _lcr_dropped = _lcr_matched_names - matched_dt_names\n"
		"    _lcr_all_doctypes = matched_doctypes\n",
	),
	(
		'        if doctype == "*":\n',
		'        if doctype == "*" or (doctype.lower() in _lcr_dropped and hook["app"] not in _lcr_apps):\n',
	),
	(
		'    no_match_reason = "" if matched_doctypes else _lucrusher_no_match_reason(frappe, elements)\n',
		'    no_match_reason = "" if matched_doctypes else frappe._("No {0} DocType matched.").format(", ".join(_lcr_apps))\n'
		"    if not matched_doctypes and not _lcr_matched_names:\n"
		'        no_match_reason += " " + _lucrusher_no_match_reason(frappe, elements)\n',
	),
	(
		'task_data.get("process_elements") or [], _lcr_page_titles)\n',
		'task_data.get("process_elements") or [], _lcr_page_titles, task_data.get("apps"))\n',
	),
)

APPS_INPUT = {
	"type": "array",
	"items": {"type": "string"},
	"description": (
		"Apps to list besides one_fm, such as processa or helpdesk. Pass it only when the user names an app."
	),
}

PROMPT_HEADING = "## Apps in a codebase scan"
PROMPT_BLOCK = (
	"The scan lists one_fm DocTypes and the DocTypes they refer to. Pass apps to scan_codebase_for_process "
	"only when the user names another app. When the scan says \"No one_fm DocType matched\", say that "
	"sentence first and never present the scan as a success."
)


def with_apps_input(xml: str) -> str:
	"""The map with the optional apps input on the scan tool; unchanged when it is there."""
	pattern = rf'<bpmn:scriptTask id="{TASK_ID}"[^>]*?spiffworkflow:aiToolParams="([^"]*)"'
	task = re.search(pattern, xml)
	if not task:
		return xml
	params = json.loads(html.unescape(task.group(1)))
	if "apps" in params["properties"]:
		return xml
	params["properties"]["apps"] = APPS_INPUT
	return xml[: task.start(1)] + html.escape(json.dumps(params)) + xml[task.end(1) :]


def with_app_rule(prompt: str) -> str:
	"""The system prompt with the apps rule appended once."""
	if PROMPT_HEADING in prompt:
		return prompt
	return f"{prompt.rstrip()}\n\n{PROMPT_HEADING}\n{PROMPT_BLOCK}\n"


def execute():
	model = frappe.db.get_value("BPMN Process Model", MODEL_NAME, ["bpmn_xml", "process_name"], as_dict=True)
	if not model or not model.process_name:
		return
	scripts = task_scripts(model.bpmn_xml)
	name = scripts.get(TASK_ID)
	script = frappe.db.get_value("Server Script", name, "script") if name else ""
	edited, changed = apply_edits(script or "", SCRIPT_EDITS, MARKER)
	if not changed and MARKER not in edited:
		frappe.log_error(title="lucrusher_scan_app_filter: scan script left as it is", message=f"{name}")
		return
	_ensure_library(LIBRARY, (DATA / "lucrusher_lib_codebase.py").read_text())
	if changed:
		frappe.db.set_value("Server Script", name, "script", edited)

	xml = with_apps_input(model.bpmn_xml)
	if xml != model.bpmn_xml:
		frappe.db.set_value("BPMN Process Model", MODEL_NAME, "bpmn_xml", xml)

	agent = frappe.db.get_value("AI Agent Configuration", {"agent_id": AGENT_ID}, "name")
	if agent:
		prompt = frappe.db.get_value("AI Agent Configuration", agent, "system_prompt") or ""
		frappe.db.set_value("AI Agent Configuration", agent, "system_prompt", with_app_rule(prompt))

	for task_id in APPROVED_TASKS:
		if scripts.get(task_id):
			_approve(model.process_name, task_id, scripts[task_id], REASON)
	from processa.api.deploy import compile_process_model

	compile_process_model(MODEL_NAME)
