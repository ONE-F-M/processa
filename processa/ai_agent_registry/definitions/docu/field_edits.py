"""Helpers for Docu's add-a-field edit: a valid fieldname from a label, and a plain reply when validation refuses it."""

import re
import unicodedata

from frappe import _
from frappe.utils import strip_html

from processa.ai_agent_registry.definitions.docu.validators import RESERVED_FIELDNAMES

_VIOLATION = re.compile(r"^field #(\d+)(?: \([^)]*\))?: (.*)$")


def fieldname_from_label(label: str, taken) -> str:
	"""A fieldname of lowercase letters, digits and underscores that starts with a letter and is not in taken."""
	ascii_label = unicodedata.normalize("NFKD", label or "").encode("ascii", "ignore").decode()
	base = re.sub(r"[^a-z0-9]+", "_", ascii_label.lower()).strip("_") or "field"
	if base[0].isdigit():
		base = f"field_{base}"
	name, suffix = base, 1
	while name in taken or name in RESERVED_FIELDNAMES:
		suffix += 1
		name = f"{base}_{suffix}"
	return name


def plain_validation_reply(message: str, fields: list, requested: list) -> str:
	"""The refusal text with each numbered field replaced by its label and the requested change named first."""
	problems = []
	for part in re.split(r"<br\s*/?>", message)[1:]:
		found = _VIOLATION.match(strip_html(part).strip())
		if not found:
			return strip_html(message).strip()
		index = int(found.group(1)) - 1
		label = (fields[index].get("label") or fields[index].get("fieldname")) if index < len(fields) else None
		problems.append(f"{label}: {found.group(2)}" if label else found.group(2))
	if not problems:
		return strip_html(message).strip()
	head = _("I could not add {0}.").format(", ".join(requested)) if requested else _("I could not make that change.")
	return head + "\n- " + "\n- ".join(problems)
