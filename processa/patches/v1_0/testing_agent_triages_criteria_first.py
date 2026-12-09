"""The Testing Agent labels each criterion before any sandbox work, and only goes on with the ones it can test.

Criteria that no running site can show (a unit test, a diff-only check, something only production has, a phone) used to cost a
full container run and end as "Could not test". Now, before the model starts:

- "Measure the PR" gives each criterion one label from its own words: ui, api, unit_test, diff_only, production_only or
  native_device. Only ui and api are testable; a criterion no rule recognises is ui, so a doubtful one is still tried.
  The labels and the count of testable criteria are saved on the run (criteria_triage, testable_count) and the instruction the
  model reads names the criteria that are not testable, so it writes no spec for them;
- the map: when no criterion is testable, gw_tier sends the run straight to Compute Verdict (no model, no site) and gw_publish
  skips the video upload, the other step that starts a container;
- "Compute Verdict" gives a criterion that is not testable "Could not test" with its reason, reason_kind not_testable, and
  triage_label on the entry, which is how the label reaches the saved verdict and the scoreboard;
- "Prepare PR Comment" passes triage_label to the comment, whose first line then counts the testable criteria;
- both Testing Agent prompts tell the agent to skip the criteria named as not testable.

A stored text is left alone when it already has the change or lacks the line the change goes on (edited by hand)."""

import frappe

MEASURE = "Testing Agent: Measure the PR"
MEASURE_ANCHOR = (
	'result["routing_reason"] = ("Opus: " + "; ".join(reasons)) if reasons else "Sonnet: small, low-risk change"\n'
)
MEASURE_BLOCK = r'''
# Triage: one label per criterion, from its own words, before any sandbox work. Only ui and api go on. Rules, first match wins; a
# criterion no rule recognises is ui, so a doubtful one is still tried rather than dropped.
_TRIAGE = [
    ("native_device", re.compile(r"\b(ios|android|native app|mobile app|flutter|push notifications?|biometric|bluetooth|nfc|physical (phone|device))\b", re.I),
     "it needs a real phone or tablet, which the sandbox does not have"),
    ("production_only", re.compile(r"\b(in production|on production|production (data|site|server|database|environment)|live (data|site|customers?)|real (customers?|users?|payroll))\b", re.I),
     "it needs production data or systems the sandbox does not have"),
    ("unit_test", re.compile(r"\b(unit tests?|a test (covers|proves|confirms|checks|includes)|tests? (cover|include|prove|confirm)|test coverage|regression tests?)\b", re.I),
     "a unit test checks it, not a running site"),
    ("diff_only", re.compile(r"\b(the diff|the patch|docstrings?|code comments?|type hints?|linter|renamed?|refactor(ed|ing)?|registered in patches\.txt|does not change (any )?behaviou?r)\b", re.I),
     "it is about the code in the diff, which no running page shows"),
]
_API = re.compile(r"\b(api|endpoint|whitelisted|json|status code|webhook)\b", re.I)
_UI = re.compile(r"\b(page|screen|button|form|list view|dialog|banner|menu|dashboard|click|opens?|shows?|displays?|visible|appears?|tab|link|column)\b", re.I)

_tri = []
for _c in task_data.get("criteria") or []:
    _m = re.match(r"^\s*(AC\s*\d+)", _c, re.I)
    if not _m:
        continue
    _label, _why = "", ""
    for _l, _p, _r in _TRIAGE:
        if _p.search(_c):
            _label, _why = _l, _r
            break
    if not _label:
        _label = "api" if _API.search(_c) and not _UI.search(_c) else "ui"
    _tri.append({"id": re.sub(r"\s+", "", _m.group(1)).upper(), "label": _label,
                 "reason": "" if _label in ("ui", "api") else "Not tested: " + _why + " (" + _label + ")."})
_skip = [t for t in _tri if t["label"] not in ("ui", "api")]
result["criteria_triage"] = _tri
result["testable_count"] = (len(task_data.get("criteria") or []) - len(_skip)) if task_data.get("criteria") else 1
if _skip and result["testable_count"]:
    result["instruction"] = (task_data.get("instruction") or "") + "\n\nNot testable here, already decided: write no spec for " + ", ".join(t["id"] + " (" + t["label"] + ")" for t in _skip) + "."
'''

VERDICT = "Testing Agent: Compute Verdict"
VERDICT_FIND = "verdict = []\n_own = 0\n"
VERDICT_FIND_ADD = '_triage = {t["id"]: t for t in (task_data.get("criteria_triage") or [])}\n'
VERDICT_BRANCH = "    if not _h:\n"
VERDICT_BRANCH_NEW = (
	'    _tri = _triage.get(_id)\n'
	'    if _tri and _tri["label"] not in ("ui", "api"):\n'
	'        _res, _why, _is_own = "Could not test", _tri["reason"], False\n'
	'        _kind = "not_testable"\n'
	'    elif not _h:\n'
)
VERDICT_ENTRY = '    _entry = {"criterion": _c, "result": _res, "reason": _why}\n'
VERDICT_ENTRY_ADD = '    if _tri:\n        _entry["triage_label"] = _tri["label"]\n'

COMMENT = "Testing Agent: Prepare PR Comment"
COMMENT_ANCHOR = '    for _k in ("checked", "failing_assertion", "reason_kind"):\n'
COMMENT_NEW = '    for _k in ("checked", "failing_assertion", "reason_kind", "triage_label"):\n'

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5d. The instruction may end with a line 'Not testable here, already decided: write no spec for AC3 (unit_test), ...'."
	" Write no spec for those criteria and do not seed data or open a page for them: their reason is already decided and goes"
	" on the comment. Test every other criterion as usual."
)

MAP = "Testing Agent v1"
MAP_EDITS = (
	# gw_tier: no testable criterion goes straight to Compute Verdict; Opus only when there is something to test
	("      <outgoing>F_opus</outgoing>\n", "      <outgoing>F_opus</outgoing>\n      <outgoing>F_no_testable</outgoing>\n"),
	(
		'<conditionExpression>review_tier == "opus"</conditionExpression>',
		'<conditionExpression>review_tier == "opus" and testable_count != 0</conditionExpression>',
	),
	(
		'<sequenceFlow id="F_opus" name="Yes: Opus"',
		'<sequenceFlow id="F_no_testable" name="No testable criterion: skip the model" sourceRef="gw_tier" targetRef="compute_verdict">\n'
		"      <conditionExpression>testable_count == 0</conditionExpression>\n"
		"    </sequenceFlow>\n"
		'    <sequenceFlow id="F_opus" name="Yes: Opus"',
	),
	("      <incoming>F_no</incoming>\n", "      <incoming>F_no</incoming>\n      <incoming>F_no_testable</incoming>\n"),
	(
		'<bpmndi:BPMNEdge id="F_opus_di"',
		'<bpmndi:BPMNEdge id="F_no_testable_di" bpmnElement="F_no_testable">\n'
		'        <ns5:waypoint x="615" y="173"/>\n        <ns5:waypoint x="615" y="60"/>\n'
		'        <ns5:waypoint x="1060" y="60"/>\n        <ns5:waypoint x="1060" y="158"/>\n'
		"      </bpmndi:BPMNEdge>\n      "
		'<bpmndi:BPMNEdge id="F_opus_di"',
	),
	# gw_publish: with nothing tested there is nothing to upload, and the upload starts a container
	("      <outgoing>F_publish</outgoing>\n", "      <outgoing>F_publish</outgoing>\n      <outgoing>F_publish_none</outgoing>\n"),
	(
		"<conditionExpression>publish == True</conditionExpression>",
		"<conditionExpression>publish == True and testable_count != 0</conditionExpression>",
	),
	(
		'<sequenceFlow id="F_publish" name="Yes"',
		'<sequenceFlow id="F_publish_none" name="Yes, nothing was tested: no upload" sourceRef="gw_publish" targetRef="prepare_comment">\n'
		"      <conditionExpression>publish == True and testable_count == 0</conditionExpression>\n"
		"    </sequenceFlow>\n"
		'    <sequenceFlow id="F_publish" name="Yes"',
	),
	("      <incoming>F_up</incoming>\n", "      <incoming>F_up</incoming>\n      <incoming>F_publish_none</incoming>\n"),
	(
		'<bpmndi:BPMNEdge id="F_publish_di"',
		'<bpmndi:BPMNEdge id="F_publish_none_di" bpmnElement="F_publish_none">\n'
		'        <ns5:waypoint x="1365" y="173"/>\n        <ns5:waypoint x="1365" y="130"/>\n'
		'        <ns5:waypoint x="1640" y="130"/>\n        <ns5:waypoint x="1640" y="158"/>\n'
		"      </bpmndi:BPMNEdge>\n      "
		'<bpmndi:BPMNEdge id="F_publish_di"',
	),
)


def _replace(text, old, new):
	"""text with old replaced by new, once; None when old is not there exactly once."""
	return text.replace(old, new, 1) if text.count(old) == 1 else None


def measure(script):
	"""The Measure the PR script with the triage added, or None when it has it or lacks the line it goes after."""
	if not script or "_TRIAGE" in script:
		return None
	return _replace(script, MEASURE_ANCHOR, MEASURE_ANCHOR + MEASURE_BLOCK)


def verdict(script):
	"""The Compute Verdict script that reports a not-testable criterion by its reason, or None."""
	if not script or "_triage" in script:
		return None
	for old, new in (
		(VERDICT_FIND, VERDICT_FIND_ADD + VERDICT_FIND),
		(VERDICT_BRANCH, VERDICT_BRANCH_NEW),
		(VERDICT_ENTRY, VERDICT_ENTRY + VERDICT_ENTRY_ADD),
	):
		script = _replace(script, old, new) if script else None
	return script


def comment(script):
	"""The Prepare PR Comment script that passes triage_label on, or None."""
	if not script or "triage_label" in script:
		return None
	return _replace(script, COMMENT_ANCHOR, COMMENT_NEW)


def testing_prompt(prompt):
	"""The prompt with step 5d added before step 6, or None when it has it or is not the text this expects."""
	if not prompt or "5d. The instruction may end" in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


def bpmn(xml):
	"""The map with the no-testable route through gw_tier and gw_publish, or None when it has it or an anchor is missing."""
	if not xml or "F_no_testable" in xml:
		return None
	for old, new in MAP_EDITS:
		xml = _replace(xml, old, new) if xml else None
	return xml


def execute():
	_save("Server Script", MEASURE, "script", measure)
	_save("Server Script", VERDICT, "script", verdict)
	_save("Server Script", COMMENT, "script", comment)
	for name in AGENTS:
		_save("AI Agent Configuration", name, "system_prompt", testing_prompt)
	_save("BPMN Process Model", MAP, "bpmn_xml", bpmn)


def _save(doctype, name, field, change):
	if not frappe.db.exists(doctype, name):
		return
	new = change(frappe.db.get_value(doctype, name, field))
	if new:
		frappe.db.set_value(doctype, name, field, new)
