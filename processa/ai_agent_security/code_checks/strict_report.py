"""What the strict script check would refuse on this site, without refusing anything."""

from xml.etree import ElementTree as ET

import frappe

from processa.ai_agent_security.code_checks.script_gate import script_task_sources
from processa.ai_agent_security.code_checks.script_validator import imported_scripts, inspect_script

CONDITION = "{http://www.omg.org/spec/BPMN/20100524/MODEL}conditionExpression"


def run() -> dict:
	"""Each newly refused name with the scripts and conditions on active maps that use it."""
	refused: dict[str, set] = {}
	for where, code, allowed in live_code():
		today = {finding["name"] for finding in inspect_script(code, allowed)}
		for finding in inspect_script(code, allowed, strict=True):
			if finding["name"] not in today:
				refused.setdefault(finding["name"], set()).add(where)
	report = {name: sorted(places) for name, places in sorted(refused.items(), key=lambda i: -len(i[1]))}
	for name, places in report.items():
		print(f"{name} ({len(places)}): {'; '.join(places[:3])}")
	return report


def live_code():
	"""Each (place, code, allowed names) that active maps run."""
	for model in frappe.get_all(
		"BPMN Process Model", filters={"is_active": 1}, fields=["name", "process_name", "bpmn_xml"]
	):
		for _label, code, allowed, bpmn_id, server_script in script_task_sources(
			model.bpmn_xml, model.process_name
		):
			yield server_script or f"{model.name}:{bpmn_id}", code, allowed
			for library, _line in imported_scripts(code):
				if library_code := frappe.db.get_value("Server Script", library, "script"):
					yield library, library_code, allowed
		for element in ET.fromstring(model.bpmn_xml.strip().encode()).iter(CONDITION):
			if (element.text or "").strip():
				yield f"condition on {model.name}", element.text.strip(), frozenset()
