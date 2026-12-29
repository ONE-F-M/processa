"""ProsAlly makes the open map executable in place instead of redrawing it.

Edits the intent classifier prompt and the Modify Process v2 script, and adds one Baseline eval case. Text already
carrying the change, or a script without each anchor exactly once, is left as it is.
"""

import json

import frappe

from processa.patches.v1_0.prosally_turns_a_step_into_a_subprocess import AGENT_ID, edit_prompt
from processa.patches.v1_0.seed_prosally_baseline_suite import BASE_ASSERTIONS, SHAPE, SUITE_TITLE

MODIFY_PATTERN = "ProsAlly%Tool Modify Process v2"
CLASSIFIER_MARKER = "make or convert the current"
CLASSIFIER_ANCHOR = "Changing what kind of shape a step is does not mean starting the process over."
CLASSIFIER_NEW = (
	CLASSIFIER_ANCHOR
	+ "\n- CRITICAL: When a diagram is open and the person asks to make or convert the current process executable, "
	"classify as MODIFY_EXISTING, not OVERWRITE_EXISTING, and write in intro: I'll make the [process name] process "
	"executable and keep every step, arrow, lane and setting."
	"\n- In reason, never say the person already confirmed or approved anything unless an earlier message shows it."
)

OPS_ANCHOR = "if _ops_base:\n    _ops_parts = []\n"
REPLY_ANCHOR = '"response": "I removed the label from '
EXEC_REPLY = "I made the process executable and kept every step, arrow, lane and setting."
REPLY_NEW = f'"response": "{EXEC_REPLY}" if _exec_xml else "I removed the label from '
LEFT_ANCHOR = "_replies.not_done_note(_skipped + _not_done)"
LEFT_NEW = (
	"_replies.not_done_note(_exec_left + [_s for _s in _skipped + _not_done "
	'if not (_exec_left and "executable" in _s.lower())])'
)
EXEC_BLOCK = r"""import re
_exec_xml = None
_exec_left = []
_exec_ask = _asked_messages[-1] if _asked_messages else ""
if process_name:
    _exec_ask = re.sub(re.escape(process_name), "", _exec_ask, flags=re.I)
_exec_asked = re.search(r"\b(?:convert|make|turn|change)\b.*\bexecutable\b", _exec_ask, re.I | re.S) and not re.search(r"\bnon\W?executable|\bnot\b|n['\u2019]t\b|\bnever\b", _exec_ask, re.I)
_exec_done = re.search(r'<(?:[\w.-]+:)?process\b[^>]*\bisExecutable="true"', current_xml)
if _exec_asked and not _exec_done and not _phased and current_xml.strip():
    _exec_open = r"^\W*(?:(?:please|kindly|just|now|ok|okay|hi|hello|can|could|would|you|i|we|want|need|like|to|let's)\W+)*"
    _exec_words = r"(?:convert|make|turn|change)\b(?:\s+(?!(?:and|then|also|but|with|step|task|sub-?process)\b)[\w'\u2019-]+)*\s+executable"
    _exec_close = r"(?:\s+(?:bpmn|process|map|diagram|version|one|please|now))*(?:\s+(?:and\s+keep|without)(?:\s+(?!(?:and|then|also|but)\b)[\w'\u2019-]+)+)?\W*$"
    _exec_only = re.search(_exec_open + _exec_words + _exec_close, _exec_ask, re.I)
    if _exec_only:
        _exec_xml = re.sub(r'(<(?:[\w.-]+:)?process\b[^>]*\bisExecutable=")false(")', r"\1true\2", current_xml)
    if _exec_xml and _exec_xml != current_xml:
        _ops_base = None
        _label_xml = _exec_xml
    else:
        _exec_xml = None
        _exec_left = ["Making the process executable. Ask for that on its own and I will do it."]
"""

CASE_TITLE = "ProsAlly makes the open map executable in place and keeps its settings"
CASE_REQUEST = "convert current process to executable"
BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
SPIFF = "http://spiffworkflow.org/bpmn/schema/1.0/core"


def execute():
	config, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	if not config:
		return
	edit_prompt(config, "intent_classifier", ((CLASSIFIER_ANCHOR, CLASSIFIER_NEW),), CLASSIFIER_MARKER)
	for name in frappe.get_all("Server Script", filters={"name": ["like", MODIFY_PATTERN]}, pluck="name"):
		text = frappe.db.get_value("Server Script", name, "script") or ""
		if patched_modify(text) != text:
			frappe.db.set_value("Server Script", name, "script", patched_modify(text))
	add_eval_case(config, process_model)
	frappe.cache.delete_value(f"agent_config:{AGENT_ID}")


def patched_modify(text: str) -> str:
	"""The Modify Process v2 script making the map executable in place; unchanged when done or an anchor is missing."""
	if "_exec_xml" in text or any(
		text.count(anchor) != 1 for anchor in (OPS_ANCHOR, REPLY_ANCHOR, LEFT_ANCHOR)
	):
		return text
	text = text.replace(OPS_ANCHOR, EXEC_BLOCK + OPS_ANCHOR, 1)
	return text.replace(REPLY_ANCHOR, REPLY_NEW, 1).replace(LEFT_ANCHOR, LEFT_NEW, 1)


def configured_map() -> str:
	"""A saved map that is not executable, with one lane, one user task carrying a setting and its drawing."""
	return (
		'<?xml version="1.0" encoding="UTF-8"?>'
		f'<bpmn:definitions xmlns:bpmn="{BPMN}" xmlns:spiffworkflow="{SPIFF}" '
		'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
		'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" id="Definitions_1">'
		'<bpmn:process id="Process_1" name="Leave Request" isExecutable="false">'
		'<bpmn:laneSet id="LaneSet_1"><bpmn:lane id="Lane_1" name="Employee">'
		"<bpmn:flowNodeRef>start</bpmn:flowNodeRef><bpmn:flowNodeRef>submit</bpmn:flowNodeRef>"
		"<bpmn:flowNodeRef>end</bpmn:flowNodeRef></bpmn:lane></bpmn:laneSet>"
		'<bpmn:startEvent id="start" name="Leave needed"><bpmn:outgoing>f1</bpmn:outgoing></bpmn:startEvent>'
		'<bpmn:userTask id="submit" name="Submit Leave Form"><bpmn:extensionElements><spiffworkflow:properties>'
		'<spiffworkflow:property name="formKey" value="leave_form" />'
		"</spiffworkflow:properties></bpmn:extensionElements>"
		"<bpmn:incoming>f1</bpmn:incoming><bpmn:outgoing>f2</bpmn:outgoing></bpmn:userTask>"
		'<bpmn:endEvent id="end" name="Leave submitted"><bpmn:incoming>f2</bpmn:incoming></bpmn:endEvent>'
		'<bpmn:sequenceFlow id="f1" sourceRef="start" targetRef="submit" />'
		'<bpmn:sequenceFlow id="f2" sourceRef="submit" targetRef="end" />'
		"</bpmn:process>"
		'<bpmndi:BPMNDiagram id="D1"><bpmndi:BPMNPlane id="P1" bpmnElement="Process_1">'
		'<bpmndi:BPMNShape id="Lane_1_di" bpmnElement="Lane_1" isHorizontal="true"><dc:Bounds x="50" y="40" width="380" height="160" /></bpmndi:BPMNShape>'
		'<bpmndi:BPMNShape id="start_di" bpmnElement="start"><dc:Bounds x="100" y="100" width="36" height="36" /></bpmndi:BPMNShape>'
		'<bpmndi:BPMNShape id="submit_di" bpmnElement="submit"><dc:Bounds x="190" y="78" width="100" height="80" /></bpmndi:BPMNShape>'
		'<bpmndi:BPMNShape id="end_di" bpmnElement="end"><dc:Bounds x="340" y="100" width="36" height="36" /></bpmndi:BPMNShape>'
		'<bpmndi:BPMNEdge id="f1_di" bpmnElement="f1"><di:waypoint x="136" y="118" /><di:waypoint x="190" y="118" /></bpmndi:BPMNEdge>'
		'<bpmndi:BPMNEdge id="f2_di" bpmnElement="f2"><di:waypoint x="290" y="118" /><di:waypoint x="340" y="118" /></bpmndi:BPMNEdge>'
		"</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"
	)


def add_eval_case(config: str, process_model: str | None) -> None:
	suite = frappe.db.get_value(
		"AI Eval Suite", {"agent_configuration": config, "title": SUITE_TITLE}, "name"
	)
	if not suite or frappe.db.exists("AI Eval Case", {"suite": suite, "title": CASE_TITLE}):
		return
	case = frappe.new_doc("AI Eval Case")
	case.suite = suite
	case.title = CASE_TITLE
	case.case_type = "Trajectory"
	case.process_model = process_model
	case.bpmn_id = SHAPE
	case.input_user_prompt = CASE_REQUEST
	case.input_context = json.dumps({"current_xml": configured_map(), "process_name": "Leave Request"})
	case.set(
		"assertions",
		[
			*BASE_ASSERTIONS,
			{"assertion_type": "regex", "value": r'"action_intent"\s*:\s*"MODIFY_EXISTING"'},
			{"assertion_type": "regex", "value": r"(?s)^(?!.*will be lost)"},
		],
	)
	case.append("expected_tool_calls", {"call_order": 1, "tool_name": "classify_intent"})
	case.insert(ignore_permissions=True)  # patch, no user session
