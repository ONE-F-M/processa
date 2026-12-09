"""A Work Item can set a criterion's label itself, and a criterion that needs a real model answer is marked needs_model up front.

"Measure the PR" labels each criterion from its own words, and the keywords sometimes get it wrong. Two changes to the stored script:

- A criterion that starts "AC3 [ui]" (or [api], [unit_test], [diff_only], [production_only], [native_device], [needs_model]) gets that
  label and the keyword rules are not used for it. A tag that is not one of those is ignored.
- A new last rule, needs_model, for a criterion about a real model's answer ("answer quality", "the model's reply is correct"). The
  sandbox has no real model, so it is marked not testable here before any container runs, instead of the agent skipping it later.
  Evals cover answer quality. The rules that come first are not touched.

Only needs_model joins the labels that are not testable, so every script that counts the testable labels (ui, api) needs no change.
The stored script is left alone when a line this changes is not there once, already has this change, or was edited by hand."""

import frappe

NAME = "Testing Agent: Measure the PR"

RULE_OLD = """     "it is about the code in the diff, which no running page shows"),
]
"""
RULE_NEW = """     "it is about the code in the diff, which no running page shows"),
    ("needs_model", re.compile(r"\\b(real (model|ai|llm) (answers?|repl(y|ies)|responses?)|model (answers?|repl(y|ies)|responses?)|answer quality|response quality|quality of the (answer|reply|response)|(answer|reply|response) is (correct|accurate|helpful))\\b", re.I),
     "it needs a real model answer, which the sandbox does not have (the evals cover answer quality)"),
]
"""

TAG_OLD = """    _label, _why = "", ""
    for _l, _p, _r in _TRIAGE:
"""
TAG_NEW = """    _label, _why = "", ""
    _x = re.match(r"^\\s*AC\\s*\\d+\\s*\\[(ui|api|unit_test|diff_only|production_only|native_device|needs_model)\\]", _c, re.I)
    if _x:
        _label, _why = _x.group(1).lower(), "its Work Item says so"
    for _l, _p, _r in ([] if _label else _TRIAGE):
"""

EDITS = [(RULE_OLD, RULE_NEW), (TAG_OLD, TAG_NEW)]


def patched(script):
	"""The script with both changes made, or None when one does not fit exactly once or the change is already there."""
	if not script or any(new in script for _, new in EDITS) or any(script.count(old) != 1 for old, _ in EDITS):
		return None
	for old, new in EDITS:
		script = script.replace(old, new)
	return script


def execute():
	new = patched(frappe.db.get_value("Server Script", NAME, "script"))
	if new:
		frappe.db.set_value("Server Script", NAME, "script", new)
