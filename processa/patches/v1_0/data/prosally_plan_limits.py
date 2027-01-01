# ruff: noqa: F821 - these are added to a library that defines the helpers they call.


def _elsewhere_text(parts: dict) -> str:
	"""What the plan cannot do on the diagram, as a short spec to copy; "" when there is nothing."""
	items = [str(item).strip() for item in parts.get("elsewhere") or [] if str(item).strip()]
	if not items:
		return ""
	return (
		frappe._(
			"I can't do these on the diagram. They need setting up elsewhere, and you can copy this list:"
		)
		+ "\n"
		+ "\n".join("- " + item for item in items)
	)


def _related_documents(documents: list, turn: dict) -> list:
	"""The documents whose title shares a word with what the person asked for."""
	said = [turn.get("user_text") or ""]
	said += [
		entry.get("content") or ""
		for entry in turn.get("chat_history") or []
		if (entry.get("role") or entry.get("type", "user")) == "user"
	]
	return [d for d in documents if _named_in(d.get("title"), " ".join(said))]
