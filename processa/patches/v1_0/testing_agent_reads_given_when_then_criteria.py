"""Read Instruction takes the Given/When/Then blocks under "Acceptance Criteria" as the criteria and stops at the next heading, so the Notes bullets are not numbered as criteria."""

import frappe

SCRIPT = "Testing Agent: Read Instruction"
HELPERS = '''_HEADING = re.compile(r"^\\s*(?!(?:Given|When|Then|And)\\b)[A-Za-z][A-Za-z ]{0,40}:\\s*$")


def _given_blocks(_lines):
    _blocks = []
    for _l in _lines:
        _s = _l.strip()
        if re.match(r"^Given\\b", _s, re.I):
            _blocks.append([_s])
        elif _blocks and re.match(r"^(When|Then|And)\\b", _s, re.I):
            _blocks[-1].append(_s)
    return ["AC" + str(_n) + " " + " | ".join(_b) for _n, _b in enumerate(_blocks, 1)]


'''
ANCHOR = "def _own_criteria(_html):\n"
CUT_OLD = "        _lines = _lines[_head[0] + 1:]\n"
CUT_NEW = (
	"        _lines = _lines[_head[0] + 1:]\n"
	"        _lines = _lines[:next((_i for _i, _l in enumerate(_lines) if _HEADING.match(_l)), len(_lines))]\n"
	"        if not any(_ITEM.match(_l) for _l in _lines) and _given_blocks(_lines):\n"
	"            return _given_blocks(_lines)\n"
)


def script(text):
	if not text or "_given_blocks" in text or text.count(ANCHOR) != 1 or text.count(CUT_OLD) != 1:
		return None
	return text.replace(ANCHOR, HELPERS + ANCHOR).replace(CUT_OLD, CUT_NEW)


def execute():
	if frappe.db.exists("Server Script", SCRIPT):
		new = script(frappe.db.get_value("Server Script", SCRIPT, "script"))
		if new:
			frappe.db.set_value("Server Script", SCRIPT, "script", new)
