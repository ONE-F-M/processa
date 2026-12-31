# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def asks_for_advice(text: str) -> bool:
	"""True when the message asks for ideas or suggestions about the process."""
	import re

	return bool(
		re.search(
			r"\b(?:suggest\w*|recommend\w*|ideas?|advi[cs]e|ways?\s+to|how\s+(?:can|could|should|would)\s+(?:we|i)|"
			r"what\s+(?:can|could|should|would)\s+(?:we|you|i)\s+(?:improve|simplify|change))\b",
			text or "",
			re.I,
		)
	)


def advice_context(
	conversation: str, message: str, process_name: str, current_xml: str, instance=None
) -> str:
	"""What an advice question adds for the explainer: who does each step, company documents and rules."""
	if not asks_for_advice(message):
		return ""
	try:
		found = search_dms_for_turn(conversation, f"{process_name} {message}", instance=instance)
		documents = [f"- {d['title']}: {d['excerpt']}" for d in found.get("results") or []]
		searched = "\\n".join(documents) or "No company document matched."
	except frappe.PermissionError:
		searched = "This person cannot read the company documents. Say that no document was checked."
	rules = (
		"The person asks for ideas, not a change. Number each idea and give: the step or steps involved, who does "
		"that work now, and the exact change proposed. Leave out any idea you cannot make that concrete, and say "
		"that you left it out. Where a company document bears on an idea, such as a step it says is now manual, "
		"follow the document and name it."
	)
	return (
		"\\n\\n"
		+ rules
		+ "\\n\\nWho does each step:\\n"
		+ step_owners(current_xml)
		+ "\\n\\nCompany documents:\\n"
		+ searched
	)


def step_owners(current_xml: str) -> str:
	"""One line per person step with its lane or assignment, or that nobody is assigned."""
	import html
	import re

	lanes = {}
	for name, body in re.findall(
		r'<(?:\w+:)?lane\b[^>]*?name="([^"]*)"[^>]*>(.*?)</(?:\w+:)?lane>', current_xml, re.S
	):
		lanes.update({ref: name for ref in re.findall(r"flowNodeRef>\s*([^<\s]+)", body)})
	lines = []
	for tag in re.findall(r"<(?:\w+:)?(?:userTask|manualTask)\b[^>]*>", current_xml):
		values = dict(re.findall(r'([\w:]+)="([^"]*)"', tag))
		who = [v for k, v in values.items() if k.split(":")[-1].startswith("assignee") and v]
		lane = lanes.get(values.get("id"))
		owner = ", ".join(([lane] if lane else []) + who) or "nobody is assigned"
		lines.append(html.unescape(f"- {values.get('name') or values.get('id')}: {owner}"))
	return "\n".join(lines) or "The diagram has no step a person does."
