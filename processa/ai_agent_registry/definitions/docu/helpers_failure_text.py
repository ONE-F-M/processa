"""The reply a Docu turn gives when the model ran out of room to write the form."""

from frappe import _


def hit_output_limit(error_code: str, error_message: str) -> bool:
	"""True when the failed tool stopped because the model reached its output-token limit."""
	return error_code == "LLMTruncatedError" or "token output limit" in (error_message or "")


def output_limit_reply() -> str:
	return _(
		"This change is too big for the model to write in one go. Ask for a smaller part of it, "
		"such as one field or one section, and I will make it."
	)
