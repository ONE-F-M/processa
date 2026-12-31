# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def feedback_output(cfg: dict, history: str, message: str) -> dict:
	"""The reply to feedback on earlier work: thanks, each point, and what changes next time."""
	system = (
		"A process designer is giving feedback on your earlier work. Thank them, then repeat each point they make, "
		"good or bad, in plain English, and for each problem say what you will do differently next time, such as "
		"checking your own preview, saying honestly when you could not place something as asked, and filling in the "
		"task settings you promised. Do not argue, offer a change, ask to proceed or claim anything is already fixed. "
		"Say the diagram was not changed."
	)
	reply = complete_sub_prompt(
		cfg, "explainer", "Conversation so far:\\n" + history + "\\n\\nFeedback: " + message, system=system
	)
	return {
		"intent": "CLARIFY",
		"action_intent": "FEEDBACK",
		"response": (reply or "").strip(),
		"options": [],
	}
