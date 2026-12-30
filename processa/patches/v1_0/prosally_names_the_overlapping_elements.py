"""ProsAlly answers an overlap question from the diagram positions, naming both shapes."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

REPLIES = "ProsAlly: Lib Stage Replies"

DIAGNOSE = "def diagnose_output("
INPUTS = "\t\tinputs = diagnose_inputs(xml, error_text, lint_issues)\n"

OVERLAP_REPLY = r'''def overlap_reply(xml: str, error_text: str, lint_issues: list) -> dict | None:
	"""Which two shapes overlap, read from the diagram positions; None when the message is not about an overlap."""
	from xml.etree import ElementTree as ET

	if not (xml or "").strip() or not any(word in error_text.lower() for word in ("overlap", "intersect")):
		return None
	root = ET.fromstring(xml)
	elements = {e.get("id"): e for e in root.iter() if e.get("id")}
	subjects = [i for i, e in elements.items() if _mentions(error_text, i) or _mentions(error_text, e.get("name"))]
	subjects = subjects or [
		f.get("id") for f in lint_issues or [] if str(f.get("rule") or "").endswith("no-overlapping-elements")
	]
	parents = {child.get("id"): parent for parent in root.iter() for child in parent if child.get("id")}
	boxes = {}
	for shape in root.iter():
		if not shape.tag.endswith("}BPMNShape"):
			continue
		bounds = next((b for b in shape if b.tag.endswith("}Bounds")), None)
		if bounds is not None:
			boxes[shape.get("bpmnElement")] = [float(bounds.get(key)) for key in ("x", "y", "width", "height")]

	def label(element_id):
		return " ".join((elements[element_id].get("name") or element_id).split())

	def overlaps(first, second):
		if parents.get(first) is not parents.get(second):
			return False
		if elements[first].get("attachedToRef") == second or elements[second].get("attachedToRef") == first:
			return False
		x1, y1, w1, h1 = boxes[first]
		x2, y2, w2, h2 = boxes[second]
		return x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1

	subjects = [i for i in subjects if i in boxes and i in elements]
	flagged = any(str(f.get("rule") or "").endswith("no-overlapping-elements") for f in lint_issues or [])
	if not subjects or not (flagged or "element" in error_text.lower()):
		return None
	lines = []
	for subject in subjects:
		others = [other for other in boxes if other != subject and other in elements and overlaps(subject, other)]
		if others:
			names = ", ".join(f'"{label(other)}"' for other in others)
			lines.append(
				frappe._('"{0}" overlaps {1}. Move "{0}": drag it on the canvas until the boxes no longer touch.').format(
					label(subject), names
				)
			)
		else:
			lines.append(frappe._('"{0}" does not overlap another element in this diagram any more.').format(label(subject)))
	return {"intent": "CLARIFY", "response": "\n\n".join(lines)}


'''
ASK_OVERLAP_FIRST = """\t\toverlap = overlap_reply(xml, error_text, lint_issues)
\t\tif overlap:
\t\t\treturn overlap
"""

EDITS = ((DIAGNOSE, OVERLAP_REPLY + DIAGNOSE), (INPUTS, ASK_OVERLAP_FIRST + INPUTS))


def execute():
	if frappe.db.exists("Server Script", REPLIES):
		apply_edits("Server Script", REPLIES, "script", EDITS, "def overlap_reply(")
