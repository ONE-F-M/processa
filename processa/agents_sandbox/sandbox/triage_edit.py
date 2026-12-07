"""Edits to the stored Testing Agent texts (Measure the PR, Compute Verdict, the prompts) that make a criterion label testable.

A stored text is changed only when every anchor is found exactly where expected, and never twice: a text that was edited by hand, or
that already has the change, comes back as None and is left alone."""

import re

TESTABLE = re.compile(r'\("ui", "api"((?:, "[a-z_]+")*)\)')
# Where Measure the PR ends the "Not testable here, already decided" line: a note for the agent goes right after it.
INSTRUCTION_ANCHOR = 'for t in _skip) + "."\n'


def allow_label(script, label):
	"""The script with `label` added to every tuple of labels that go on to the sandbox, or None when there is none or it is already in."""
	if not script or not TESTABLE.search(script) or any(f'"{label}"' in m.group(0) for m in TESTABLE.finditer(script)):
		return None
	return TESTABLE.sub(lambda m: f'("ui", "api"{m.group(1)}, "{label}")', script)


def instruct(script, label, note):
	"""Measure the PR with a line added to the instruction naming the criteria of `label` and saying how to test them, or None.

	`note` is the text after the ids, for example "Write a spec that ...". It must not contain a double quote."""
	marker = f'_{label}_ids = ['
	if not script or marker in script or script.count(INSTRUCTION_ANCHOR) != 1 or '"' in note:
		return None
	block = (
		f'_{label}_ids = [t["id"] for t in _tri if t["label"] == "{label}"]\n'
		f"if _{label}_ids:\n"
		f'    result["instruction"] = (result.get("instruction") or task_data.get("instruction") or "") + "\\n\\n{label} criteria: " + '
		f'", ".join(_{label}_ids) + ". {note}"\n'
	)
	return script.replace(INSTRUCTION_ANCHOR, INSTRUCTION_ANCHOR + block)


def replace_once(text, old, new):
	"""The text with `old` replaced by `new`, or None when `old` is not there exactly once or `new` already is."""
	if not text or new in text or text.count(old) != 1:
		return None
	return text.replace(old, new)
