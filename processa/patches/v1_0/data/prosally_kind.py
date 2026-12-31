"""Added to ProsAlly: Lib Stage Replies."""


def kind_stated(texts: list) -> bool:
	"""True when the person has said in one of texts whether the process is executable."""
	import re

	said = r"\b(?:non[\s-]?)?executable\b|\bguide\s+(?:that\s+)?people\s+follow\b|\bsystem\s+runs\s+it\b|\bdocumentation\s+(?:only|process)\b"
	return any(re.search(said, text or "", re.I) for text in texts)
