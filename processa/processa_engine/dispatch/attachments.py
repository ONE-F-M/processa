"""Files a person attached to a chat turn, read for the model: images and PDF pages as images, text files as text."""

import base64
import io
import mimetypes

import frappe
import pypdf
from frappe import _

IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
TEXT_TYPES = frozenset({"application/json", "application/xml"})
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 50_000
MAX_PDF_PAGES = 20


def task_files(task) -> list:
	"""The files attached to the turn: on the task itself, or on the calling task when the step runs as a tool."""
	return (
		(getattr(task, "data", None) or {}).get("files")
		or (getattr(task, "process_data", None) or {}).get("files")
		or []
	)


def conversation_files(conversation: str, files: list | None) -> list:
	"""This turn's files, else the files last attached in the conversation, so a follow-up turn still sees them."""
	key = f"chat_files:{conversation}"
	if files:
		frappe.cache.set_value(key, files)  # kept in the Redis cache: a cache flush forgets them
		return files
	return frappe.cache.get_value(key) or []


def with_attachments(user: str, files: list | None) -> dict:
	"""complete() arguments for a prompt and the turn's files: text files added to the prompt, images passed as images."""
	images, attached_text = read_attachments(files) if files else ([], "")
	kwargs = {"user": f"{user}\n\n{attached_text}" if attached_text else user}
	if images:
		kwargs["images"] = images
	return kwargs


def read_attachments(file_urls: list | None) -> tuple[list, str]:
	"""The images to send with the prompt, and a text block with the text files and the files not read."""
	images, parts = [], []
	for url in file_urls or []:
		name = frappe.db.get_value("File", {"file_url": url}, "name")
		if not name:
			parts.append(_not_read(url.rsplit("/", 1)[-1], _("it could not be found")))
			continue
		file = frappe.get_doc("File", name)
		media_type = mimetypes.guess_type(file.file_name or "")[0] or ""
		if media_type in IMAGE_TYPES:
			content = file.get_content()
			if len(content) > MAX_IMAGE_BYTES:
				parts.append(_not_read(file.file_name, _("it is larger than 5 MB")))
			else:
				images.append({"media_type": media_type, "data": base64.b64encode(content).decode()})
		elif media_type.startswith("text/") or media_type in TEXT_TYPES:
			parts.append(_text_file(file))
		elif media_type == "application/pdf":
			pdf_images, pdf_text = _pdf_file(file)
			images += pdf_images
			if pdf_text:
				parts.append(pdf_text)
		else:
			parts.append(_not_read(file.file_name, _("this file type cannot be read")))
	return images, "\n\n".join(parts)


def _pdf_file(file) -> tuple[list, str]:
	"""A PDF's embedded page images, or its text when it has no images."""
	pages = pypdf.PdfReader(io.BytesIO(file.get_content())).pages
	if len(pages) > MAX_PDF_PAGES:
		return [], _not_read(file.file_name, _("it has more than {0} pages").format(MAX_PDF_PAGES))
	images = []
	for page in pages:
		for image in page.images:
			media_type = "image/png" if image.name.lower().endswith(".png") else "image/jpeg"
			images.append({"media_type": media_type, "data": base64.b64encode(image.data).decode()})
	if images:
		return images, ""
	text = "\n".join(page.extract_text() for page in pages).strip()
	if not text:
		return [], _not_read(file.file_name, _("it has no readable pages"))
	return [], _("Attached file {0}:").format(file.file_name) + f"\n```\n{text[:MAX_TEXT_CHARS]}\n```"


def _text_file(file) -> str:
	content = file.get_content()
	text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else content
	if len(text) > MAX_TEXT_CHARS:
		return _not_read(file.file_name, _("it is longer than {0} characters").format(MAX_TEXT_CHARS))
	return _("Attached file {0}:").format(file.file_name) + f"\n```\n{text}\n```"


def _not_read(file_name: str, reason: str) -> str:
	return _(
		"The attached file {0} was not read: {1}. Tell the person this, then answer their message."
	).format(file_name, reason)
