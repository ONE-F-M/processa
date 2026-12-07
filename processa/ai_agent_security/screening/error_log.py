# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Hides request credentials in Error Log text before it is stored."""

import re

PLACEHOLDER = "********"
# The header as a dict entry, a (name, value) pair or a plain line; an f-string placeholder is left alone.
AUTHORIZATION = re.compile(
	r"""(['"]?Authorization['"]?\s*[:=,]\s*['"]?(?:token|Bearer|Basic)\s+)(?!\{)[^'"\s,})]+""",
	re.IGNORECASE,
)
GITHUB_TOKEN = re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}")


def hide_error_log_credentials(doc, method=None):
	"""Error Log before_insert: hide credentials in the stored traceback."""
	if doc.error:
		doc.error = hide_credentials(doc.error)


def hide_credentials(text: str) -> str:
	"""Replace Authorization header values and GitHub tokens in text with the placeholder."""
	return GITHUB_TOKEN.sub(PLACEHOLDER, AUTHORIZATION.sub(rf"\g<1>{PLACEHOLDER}", text))
