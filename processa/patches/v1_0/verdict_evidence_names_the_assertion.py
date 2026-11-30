"""A passing criterion's evidence says what its spec asserted, and whether the check had anything to film.

A criterion the Testing Agent checked through the API (an assertion tagged "(server, REST)") passed with the evidence "Passes on the PR
head and fails on the base." and a video of a browser that only logged in, so the comment looked as if the same footage backed every
criterion. Compute Verdict now reads the "// ASSERT ACn: ..." lines of the specs Write Spec stored and adds, to each pass:

- "Checked through the API; no video." when none of the criterion's assertions is tagged (UI), and
- "Checked: <the first assertion>" so the comment shows what was asserted.

The sandbox sends a video only for criteria with a (UI) assertion, by the same rule. A criterion with no recorded assertion line keeps
its old evidence. The verdict itself (Pass, Fail, Could not test) is not touched."""

import frappe

NAME = "Testing Agent: Compute Verdict"
ANCHOR_FIND = "verdict = []\n_own = 0\n"
FIND = """# The assertion lines each spec states for a criterion ("// ASSERT ACn: ... (UI)" or "(server, REST)"), from the specs Write Spec stored.
_asserted = {}
if instance:
    _specs = {}
    for _w in frappe.get_all("Agent Sandbox Run", filters={"caller_instance": instance.name, "action": "write_spec"}, fields=["request_payload"], order_by="creation asc", limit_page_length=100):
        _a = (frappe.parse_json(_w.request_payload or "{}") or {}).get("args") or {}
        if _a.get("file"):
            _specs[_a["file"]] = _a.get("content") or ""
    for _text in _specs.values():
        for _hit in re.finditer(r"//\\s*ASSERT\\s+(AC\\s*\\d+)\\s*:\\s*(.+)", _text, re.I):
            _asserted.setdefault(re.sub(r"\\s+", "", _hit.group(1)).upper(), []).append(re.sub(r"\\s+", " ", _hit.group(2)).strip())

"""
ANCHOR_PASS = """        _why = "Passes on the PR head" + (" and fails on the base." if _b else ".") + (" One spec was flaky." if "flaky" in _states else "")\n"""
PASS = """        _lines = _asserted.get(_id) or []
        if _lines:
            if not [_l for _l in _lines if "(ui" in _l.lower()]:
                _why += " Checked through the API; no video."
            _why += " Checked: " + _lines[0][:150] + (" (and " + str(len(_lines) - 1) + " more)" if len(_lines) > 1 else "")
"""


def execute():
	script = frappe.db.get_value("Server Script", NAME, "script")
	if not script or "_asserted" in script or ANCHOR_FIND not in script or ANCHOR_PASS not in script:
		return
	script = script.replace(ANCHOR_FIND, FIND + ANCHOR_FIND).replace(ANCHOR_PASS, ANCHOR_PASS + PASS)
	frappe.db.set_value("Server Script", NAME, "script", script)
