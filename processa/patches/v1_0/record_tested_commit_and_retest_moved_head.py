"""The Work Item records the commit the Testing Agent tested, and the Testing Agent runs again when the PR moved.

Stored records change, each by exact-anchor replace, and a record that already has the change or lacks its anchor is left alone:

- Testing Agent: Prepare PR Comment: the commit the sandbox checked out (not the head read before the run) is shown short
  in the comment and passed on as tested_sha;
- Testing Agent: Comment on the Work Item: shows it and writes it to Work Item.test_head_sha;
- Set PR Link: a Work Item that gets a PR link and has no verdict is marked Not tested (the script writes with db.set_value,
  which skips the Work Item controller);
- Software Development: Compare Tested Commit (new): before Pending Review, compares the PR head with the tested commit;
- the active Software Development map: Request Review leads to a github get_pull_request step, that script and a gateway.
  A moved head sends the process back to the Testing Agent brief once; an unreadable head sets Not tested and carries on."""

import frappe

COMMENT = "Testing Agent: Prepare PR Comment"
COMMENT_OLD = (
	'result["comment_summary"] = "Run on " + str(task_data.get("head_sha") or "")[:8]'
	' + ". The result of each criterion is decided from the spec runs, not from a model\'s report."\n'
)
COMMENT_NEW = '''_tested = str(task_data.get("head_sha") or "")
if instance:
    _co = frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name, "action": "checkout_pr_head", "state": "completed"}, fields=["result"], order_by="creation desc", limit_page_length=1)
    if _co and _co[0].result:
        _tested = str((frappe.parse_json(_co[0].result) or {}).get("pr_head_sha") or _tested)
result["tested_sha"] = _tested
result["comment_summary"] = "Run on " + _tested[:8] + ". The result of each criterion is decided from the spec runs, not from a model's report."
'''

WORK_ITEM_COMMENT = "Testing Agent: Comment on the Work Item"
WI_OLD = '''    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)
    frappe.db.set_value("Work Item", _wi, {"test_verdict": _overall, "test_run": context_docname})
'''
WI_NEW = '''    _sha = str(task_data.get("tested_sha") or task_data.get("head_sha") or "")
    if _sha:
        _text += "<br>Tested commit: " + _sha[:8]
    frappe.get_doc("Work Item", _wi).add_comment("Comment", _text)
    frappe.db.set_value("Work Item", _wi, {"test_verdict": _overall, "test_run": context_docname, "test_head_sha": _sha})
'''

SET_PR_LINK = "Set PR Link"
SET_OLD = '    frappe.db.set_value("Work Item", context_docname, "pr_link", pr_url)\n'
SET_NEW = SET_OLD + '''    if not frappe.db.get_value("Work Item", context_docname, "test_verdict"):
        frappe.db.set_value("Work Item", context_docname, "test_verdict", "Not tested")
'''

COMPARE = "Software Development: Compare Tested Commit"
COMPARE_SCRIPT = '''# Software Development: before Pending Review, compare the PR head with the commit the Testing Agent tested.
# head_moved sends the process back to the Testing Agent once; an unreadable or twice-moved head sets Not tested and carries on.
_head = str((task_data.get("head_pr") or {}).get("head_sha") or "").strip()
_tested = str(frappe.db.get_value("Work Item", context_docname, "test_head_sha") or "").strip()
result["head_moved"] = False
_why = ""
if not _head:
    _why = "The PR head could not be read from GitHub, so the verdict is Not tested."
elif _tested and _head != _tested:
    if task_data.get("retested"):
        _why = "The PR moved again after the second test, so the verdict is Not tested."
    else:
        result["head_moved"] = True
        result["retested"] = True
if _why:
    frappe.db.set_value("Work Item", context_docname, "test_verdict", "Not tested")
    frappe.get_doc("Work Item", context_docname).add_comment("Comment", "<b>Testing Agent</b><br>" + _why)
'''

_COMPARE_NODES = """    <bpmn2:serviceTask id="Activity_CompareHead" name="Read the PR head" ns1:serviceType="connector" ns1:connectorId="github" ns1:operation="get_pull_request" ns1:connectorParams="{&quot;owner&quot;: &quot;{{ task_data.gh_owner }}&quot;, &quot;repo&quot;: &quot;{{ task_data.gh_repo }}&quot;, &quot;number&quot;: &quot;{{ task_data.gh_number }}&quot;}" ns1:resultVariable="head_pr" ns1:failOnError="false">
      <bpmn2:documentation>Reads the pull request's current head commit from GitHub. If GitHub cannot be read, the next step sets Not tested and the process carries on.</bpmn2:documentation>
      <bpmn2:incoming>Flow_RV_2</bpmn2:incoming>
      <bpmn2:outgoing>Flow_HD_1</bpmn2:outgoing>
    </bpmn2:serviceTask>
    <bpmn2:scriptTask id="Activity_CheckTestedCommit" name="Compare the head with the tested commit" ns1:serverScript="Software Development: Compare Tested Commit">
      <bpmn2:incoming>Flow_HD_1</bpmn2:incoming>
      <bpmn2:outgoing>Flow_HD_2</bpmn2:outgoing>
      <bpmn2:script>Software Development: Compare Tested Commit</bpmn2:script>
    </bpmn2:scriptTask>
    <bpmn2:exclusiveGateway id="Gateway_HeadMoved" name="Did the PR move since it was tested?" default="Flow_HD_3">
      <bpmn2:incoming>Flow_HD_2</bpmn2:incoming>
      <bpmn2:outgoing>Flow_HD_3</bpmn2:outgoing>
      <bpmn2:outgoing>Flow_HD_4</bpmn2:outgoing>
    </bpmn2:exclusiveGateway>
"""
_FLOW_OLD = '<bpmn2:sequenceFlow id="Flow_RV_2" sourceRef="Activity_RequestReview" targetRef="Activity_SetPendingReview" />'
_FLOWS_NEW = (
	'<bpmn2:sequenceFlow id="Flow_RV_2" sourceRef="Activity_RequestReview" targetRef="Activity_CompareHead" />\n'
	'    <bpmn2:sequenceFlow id="Flow_HD_1" sourceRef="Activity_CompareHead" targetRef="Activity_CheckTestedCommit" />\n'
	'    <bpmn2:sequenceFlow id="Flow_HD_2" sourceRef="Activity_CheckTestedCommit" targetRef="Gateway_HeadMoved" />\n'
	'    <bpmn2:sequenceFlow id="Flow_HD_3" name="No" sourceRef="Gateway_HeadMoved" targetRef="Activity_SetPendingReview" />\n'
	'    <bpmn2:sequenceFlow id="Flow_HD_4" name="Yes: test again" sourceRef="Gateway_HeadMoved" targetRef="Activity_TA_Brief">\n'
	"      <bpmn2:conditionExpression>head_moved</bpmn2:conditionExpression>\n"
	"    </bpmn2:sequenceFlow>"
)
_SHAPES = """      <bpmndi:BPMNShape id="Activity_CompareHead_di" bpmnElement="Activity_CompareHead"><dc:Bounds x="2300" y="2130" width="100" height="80" /></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="Activity_CheckTestedCommit_di" bpmnElement="Activity_CheckTestedCommit"><dc:Bounds x="2450" y="2130" width="100" height="80" /></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="Gateway_HeadMoved_di" bpmnElement="Gateway_HeadMoved" isMarkerVisible="true"><dc:Bounds x="2600" y="2145" width="50" height="50" /></bpmndi:BPMNShape>
      <bpmndi:BPMNEdge id="Flow_HD_1_di" bpmnElement="Flow_HD_1"><di:waypoint x="2400" y="2170" /><di:waypoint x="2450" y="2170" /></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="Flow_HD_2_di" bpmnElement="Flow_HD_2"><di:waypoint x="2550" y="2170" /><di:waypoint x="2600" y="2170" /></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="Flow_HD_3_di" bpmnElement="Flow_HD_3"><di:waypoint x="2625" y="2145" /><di:waypoint x="2625" y="2000" /><di:waypoint x="2220" y="2000" /></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="Flow_HD_4_di" bpmnElement="Flow_HD_4"><di:waypoint x="2625" y="2195" /><di:waypoint x="2625" y="2300" /><di:waypoint x="1500" y="2300" /></bpmndi:BPMNEdge>
"""
_PENDING_NODE = '    <bpmn2:serviceTask id="Activity_SetPendingReview"'
_PENDING_IN = "<bpmn2:incoming>Flow_RV_2</bpmn2:incoming>\n      <bpmn2:outgoing>Flow_pr6</bpmn2:outgoing>"
_BRIEF_IN = "<bpmn2:incoming>Flow_IT_1</bpmn2:incoming>"
_PLANE_END = "</bpmndi:BPMNPlane>"
MAP_NAME_FILTER = {"process_name": "Software Development", "is_active": 1}


def prepare_pr_comment(script):
	"""The script with the tested commit, or None when it has it or is not the text this expects."""
	if not script or "tested_sha" in script or script.count(COMMENT_OLD) != 1:
		return None
	return script.replace(COMMENT_OLD, COMMENT_NEW)


def work_item_comment(script):
	"""The script writing test_head_sha, or None when it does or is not the text this expects."""
	if not script or "test_head_sha" in script or script.count(WI_OLD) != 1:
		return None
	return script.replace(WI_OLD, WI_NEW)


def set_pr_link(script):
	"""The script marking a Work Item Not tested when it gets a PR link, or None when it does or is not the text this expects."""
	if not script or "Not tested" in script or script.count(SET_OLD) != 1:
		return None
	return script.replace(SET_OLD, SET_NEW)


def map_xml(xml):
	"""The map with the head comparison before Pending Review, or None when it has it or is not the map this expects."""
	anchors = (_FLOW_OLD, _PENDING_NODE, _PENDING_IN, _BRIEF_IN, _PLANE_END)
	if not xml or "Activity_CompareHead" in xml or any(xml.count(a) != 1 for a in anchors):
		return None
	xml = xml.replace(_FLOW_OLD, _FLOWS_NEW)
	xml = xml.replace(_PENDING_NODE, _COMPARE_NODES + _PENDING_NODE)
	xml = xml.replace(_PENDING_IN, _PENDING_IN.replace("Flow_RV_2", "Flow_HD_3"))
	xml = xml.replace(_BRIEF_IN, _BRIEF_IN + "\n      <bpmn2:incoming>Flow_HD_4</bpmn2:incoming>")
	return xml.replace(_PLANE_END, _SHAPES + "    " + _PLANE_END)


def execute():
	for name, change in ((COMMENT, prepare_pr_comment), (WORK_ITEM_COMMENT, work_item_comment), (SET_PR_LINK, set_pr_link)):
		if frappe.db.exists("Server Script", name) and (new := change(frappe.db.get_value("Server Script", name, "script"))):
			frappe.db.set_value("Server Script", name, "script", new)
	_save_compare_script()
	for name in frappe.get_all("BPMN Process Model", filters=MAP_NAME_FILTER, pluck="name"):
		if new := map_xml(frappe.db.get_value("BPMN Process Model", name, "bpmn_xml")):
			frappe.db.set_value("BPMN Process Model", name, "bpmn_xml", new)
			_recompile(name)


def _save_compare_script():
	if frappe.db.exists("Server Script", COMPARE):
		frappe.db.set_value("Server Script", COMPARE, "script", COMPARE_SCRIPT)
		return
	frappe.get_doc({
		"doctype": "Server Script", "name": COMPARE, "script_type": "API", "allow_guest": 0, "disabled": 0, "script": COMPARE_SCRIPT,
	}).insert(ignore_permissions=True)  # patch, no user session


def _recompile(name):
	from processa.api.deploy import compile_process_model

	compile_process_model(name)
