"""The Testing Agent tests the Work Item's own criteria: same count, same order, same wording.

The orchestrator wrote the criteria list itself, so it sometimes merged several criteria into one and sometimes added
ones the Work Item never had ("open the page"). Four stored texts change, each by exact-anchor replace:

- the Orchestrator Agent prompt: it copies the Work Item's criteria as they are, and only proposes a list for free text;
- Testing Agent: Read Instruction: the criteria come from the Work Item's description when it has numbered or bulleted
  ones. Several checks inside one criterion stay inside it (AC3 | AC3.1 | AC3.2). With none, the orchestrator's list is
  used and the run is marked "derived". The final list and a count check are saved on the run before any spec is written;
- both Testing Agent prompts: a criterion that cannot be tested here stays, with the reason;
- Testing Agent: Prepare PR Comment: the comment says when the list is derived or when the orchestrator's count differed.

A record is left alone when it already has the change, or when it does not have the line the change goes on (edited by hand)."""

import frappe

ORCHESTRATOR = "Orchestrator Agent"
OLD_BULLET = (
	"- In your instruction to a specialist, write the acceptance criteria from the brief as a numbered list (AC1, AC2 and so on) in the"
	" reporter's own words. If the brief gives none, say so in the instruction and do not invent any. The numbered list belongs in the"
	" instruction only; your final report stays plain sentences."
)
NEW_BULLET = (
	"- In your instruction to a specialist, the acceptance criteria are the Work Item's own, never yours. When the brief has numbered or"
	" bulleted criteria, write exactly those as AC1, AC2 and so on: the same count, in the same order, in the reporter's own words."
	" Never merge two criteria, never split one, never add one the Work Item does not have. When one criterion holds several checks,"
	" keep it one criterion and list the checks under it as AC3.1, AC3.2. A step with no requirement of its own (open a page, log in,"
	" seed data) is not a criterion; the Testing Agent does it inside a spec. A criterion that cannot be tested on a running site"
	" (unit test only, diff only, production only) stays in the list: add the reason after it. If the brief has only free text,"
	" propose a numbered list from it. The numbered list belongs in the instruction only; your final report stays plain sentences."
)

READ_INSTRUCTION = "Testing Agent: Read Instruction"
READ_ANCHOR_PARSE = 'if re.match(r"^AC\\s*\\d+\\b", _line, re.I):'
READ_PARSE = 'if re.match(r"^AC\\s*\\d+\\b(?!\\.\\d)", _line, re.I):'
READ_ANCHOR = 'criteria = [" | ".join(c) for c in criteria]\n'
READ_BLOCK = r'''
# The criteria are the Work Item's own: same count, same order, same wording. The orchestrator's list above is used only when the
# Work Item has none of its own (free text), and then the run is marked "derived". Both go on the run before any spec is written.
_AC = re.compile(r"^\s*(?:[-*•]\s*)?\**AC\s*\d+\**\s*(?:[:)\-]|\.(?!\d))\s*(.+?)\s*$", re.I)
_ITEM = re.compile(r"^(\s*)(?:[-*•]|\d+[.)])\s+(.+?)\s*$")
_SUB = re.compile(r"^\s*(?:AC\s*\d+\.\d+|\d+\.\d+|\(?[a-z][.)]\s|(?:Given|When|Then|And)\b)", re.I)
_SUBID = re.compile(r"^(?:AC\s*\d+\.\d+|\d+\.\d+|\(?[a-z][.)])\s*[:\-]?\s*", re.I)


def _own_criteria(_html):
    _html = re.sub(r"<br\s*/?>|</p>|</div>|</h\d>", "\n", _html or "", flags=re.I)
    _depth = 0
    _parts = []
    for _t in re.split(r"(</?(?:ul|ol|li)\b[^>]*>)", _html, flags=re.I):
        _n = _t.lower()
        if _n.startswith("<ul") or _n.startswith("<ol"):
            _depth += 1
        elif _n.startswith("</ul") or _n.startswith("</ol"):
            _depth = max(0, _depth - 1)
        elif _n.startswith("<li"):
            _parts.append("\n" + "  " * max(0, _depth - 1) + "- ")
        elif _n.startswith("</li"):
            _parts.append("\n")
        else:
            _parts.append(_t)
    _text = re.sub(r"<[^>]+>", "", "".join(_parts))
    for _a, _b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " "), ("&amp;", "&")):
        _text = _text.replace(_a, _b)
    _lines = _text.split("\n")
    _numbered = [_l for _l in _lines if _AC.match(_l)]
    _base = 0
    if not _numbered:
        _head = [_i for _i, _l in enumerate(_lines) if re.search(r"acceptance criteria", _l, re.I) and not _ITEM.match(_l)]
        if not _head:
            return []
        _lines = _lines[_head[0] + 1:]
        _items = [len(_ITEM.match(_l).group(1)) for _l in _lines if _ITEM.match(_l)]
        _base = min(_items) if _items else 0
    _found = []
    for _l in _lines:
        _s = _l.strip()
        _m = _AC.match(_l) if _numbered else _ITEM.match(_l)
        if _m and (_numbered or len(_m.group(1)) <= _base):
            _found.append([(_m.group(1) if _numbered else _m.group(2)).strip()])
        elif not _s:
            if _numbered:
                _found.append(None)
        elif _found and _found[-1] is not None and (_SUB.match(_l) or _ITEM.match(_l)):
            _found[-1].append(_ITEM.match(_l).group(2).strip() if _ITEM.match(_l) else _s)
        elif not _numbered and _found:
            break
    _out = []
    for _c in [_x for _x in _found if _x]:
        _n = len(_out) + 1
        _entry = "AC" + str(_n) + " " + _c[0]
        _k = 0
        for _sub in _c[1:]:
            if re.match(r"^(Given|When|Then|And)\b", _sub, re.I):
                _entry += " | " + _sub
            else:
                _k += 1
                _entry += " | AC" + str(_n) + "." + str(_k) + " " + _SUBID.sub("", _sub)
        _out.append(_entry)
    return _out


_own = _own_criteria(frappe.db.get_value("Work Item", work_item, "description") if work_item else "")
_asked = len(criteria)
criteria_source = "instruction"
if _own:
    criteria = _own
    criteria_source = "work_item"
elif work_item:
    criteria_source = "derived"
result["criteria_source"] = criteria_source
result["criteria_check"] = {"work_item_count": len(_own), "orchestrator_count": _asked, "mismatch": bool(_own) and len(_own) != _asked}
'''

AGENTS = ("Testing Agent - Sonnet", "Testing Agent Opus")
BEFORE = "\n6. Tag a test @ui"
STEP = (
	"\n5c. The criteria in your instruction are the Work Item's own and final: test exactly those, one spec each, and never add,"
	" merge, split or drop one (this replaces any numbering of your own in step 1 when the instruction lists criteria). Opening a"
	" page, logging in and seeding data are steps inside a spec, never criteria. Several checks inside one criterion are sub-checks"
	" (AC3.1, AC3.2): they stay in that criterion's spec, and the criterion passes only when all of them pass. A criterion that"
	" cannot be tested here (a unit test, a diff-only check, something only production has) still gets a spec that starts with"
	" test.skip(true, 'cannot be tested here: <unit test only | diff only | production only>: <why>'), so it stays in the report with its reason."
)

COMMENT = "Testing Agent: Prepare PR Comment"
COMMENT_ANCHOR = 'result["videos_linked"] = len(_links)\n'
COMMENT_ADD = '''_chk = task_data.get("criteria_check") or {}
if task_data.get("criteria_source") == "derived":
    result["comment_summary"] += " The Work Item has no numbered criteria, so this list was derived from its free text."
if _chk.get("mismatch"):
    result["comment_summary"] += " The orchestrator's list had " + str(_chk.get("orchestrator_count")) + " criteria but the Work Item has " + str(_chk.get("work_item_count")) + "; the Work Item's list was used."
'''


def orchestrator_prompt(prompt):
	"""The prompt with the criteria bullet replaced, or None when it already is, or the old bullet is not there."""
	if not prompt or NEW_BULLET in prompt or prompt.count(OLD_BULLET) != 1:
		return None
	return prompt.replace(OLD_BULLET, NEW_BULLET)


def read_instruction(script):
	"""The script taking its criteria from the Work Item, or None when it already does or is not the text this expects."""
	if not script or "_own_criteria" in script or script.count(READ_ANCHOR) != 1 or script.count(READ_ANCHOR_PARSE) != 1:
		return None
	return script.replace(READ_ANCHOR_PARSE, READ_PARSE).replace(READ_ANCHOR, READ_ANCHOR + READ_BLOCK)


def testing_prompt(prompt):
	"""The prompt with step 5c added before step 6, or None when it has it or is not the text this expects."""
	if not prompt or "5c. The criteria in your instruction" in prompt or prompt.count(BEFORE) != 1:
		return None
	return prompt.replace(BEFORE, STEP + BEFORE)


def pr_comment(script):
	"""The script saying when the list is derived or differed in count, or None when it does, or is not the text this expects."""
	if not script or "criteria_source" in script or script.count(COMMENT_ANCHOR) != 1:
		return None
	return script.replace(COMMENT_ANCHOR, COMMENT_ANCHOR + COMMENT_ADD)


def execute():
	_save("AI Agent Configuration", ORCHESTRATOR, "system_prompt", orchestrator_prompt)
	for name in AGENTS:
		_save("AI Agent Configuration", name, "system_prompt", testing_prompt)
	_save("Server Script", READ_INSTRUCTION, "script", read_instruction)
	_save("Server Script", COMMENT, "script", pr_comment)


def _save(doctype, name, field, change):
	if not frappe.db.exists(doctype, name):
		return
	new = change(frappe.db.get_value(doctype, name, field))
	if new:
		frappe.db.set_value(doctype, name, field, new)
