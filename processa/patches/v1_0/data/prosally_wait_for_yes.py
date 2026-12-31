# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def approves(conversation: str, user_text: str) -> bool:
	"""True when user_text says yes to the pending card: a plain yes, or one of its yes buttons."""
	said = user_text.strip()
	options = (last_bot_metadata(conversation).get("agent_result") or {}).get("options") or []
	return confirmation_reply(said) == "yes" or (said.lower().startswith("yes") and said in options)


def asks_for_plan_first(text: str) -> bool:
	"""True when the message asks to see the plan, or to hold a change, before anything is drawn."""
	import re

	return bool(
		re.search(
			r"\b(?:tell|show|give)\s+me\s+(?:your|the|a)\s+plan\b|\bplan\s+(?:first|before)\b"
			r"|\bhold\s+(?:that|this)\s+(?:one|change|thought)\b|\bhold\s+off\b",
			text or "",
			re.I,
		)
	)
