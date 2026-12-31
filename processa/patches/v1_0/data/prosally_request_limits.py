# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def without_limits(text: str) -> str:
	"""The message without its "do not", "never" and "without" clauses, which limit a change and are not it."""
	import re

	limit = r"\s*(?:[-*]\s*|\(?\w\)\s*)?(?:(?:no|and|but|also|please)\b,?\s*)*(do\s+not|don['\u2019]?t|never|without)\b"
	kept = []
	for sentence in re.split(r"\n+|(?<=[.!;])\s+|(?<=\?)\s+(?=[A-Z(])", text or ""):
		found = re.match(limit, sentence, re.I)
		if not found:
			kept.append(sentence)
			continue
		# A leading "without ..." ends at its comma; the others only where the sentence turns to an ask.
		turn = r",\s+" if found.group(1).lower() == "without" else r",\s+(?:but|just|only|instead)\s+"
		kept += re.split(turn, sentence, maxsplit=1, flags=re.I)[1:]
	return "\n".join(part for part in kept if part.strip())


def only_limits_output(message: str) -> dict | None:
	"""The answer to a message that only says what not to do; None when it asks for anything."""
	if not (message or "").strip() or without_limits(message):
		return None
	reply = frappe._("Understood, I will leave that out. What would you like me to change?")
	return {"intent": "CLARIFY", "action_intent": None, "response": reply, "options": []}


def clear_parts_beside(current_xml: str, text: str, missing: str) -> bool:
	"""Whether another part of the message names something on the diagram, apart from the missing name."""
	import re

	names = [
		_squash(name) for kind, name in element_names(current_xml).values() if name and kind != "sequenceFlow"
	]
	return any(
		_squash(missing) not in _squash(part)
		and any(len(name) > 3 and name in _squash(part) for name in names)
		for part in re.split(r"\n+|(?<=[.!;])\s+|(?=\([a-z0-9]\))", text)
	)
