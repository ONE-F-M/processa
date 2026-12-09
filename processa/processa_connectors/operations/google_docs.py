# Copyright (c) 2026, one-fm and contributors
"""Google Docs connector handlers over google/docs.py."""

import base64
import json

from processa.processa_connectors.google import docs as gdocs
from processa.processa_connectors.google import drive as gdrive

# What the screenshots setting must name for a capture to be possible.
_SCREENSHOT_SETTINGS = ("target_app", "git_branch", "run_id", "role", "session")


def _truthy(v):
	return v is True or str(v or "").strip().lower() in ("1", "true", "yes", "on")


def append_text(params, ctx):
	return gdocs.append_text(params["document"], params.get("text") or "")


def fill_template(params, ctx):
	"""Fill every placeholder in a copied template from values, a JSON object of placeholder to replacement.

	failIfUnfilled, on by default, turns a placeholder that matched nothing into an error.
	"""
	values = params.get("values")
	if isinstance(values, str):
		values = json.loads(values or "{}")
	if not isinstance(values, dict):
		raise ValueError("fillTemplate 'values' must be a JSON object of placeholder to replacement")

	result = gdocs.fill_template(
		params["document"], values, match_case=_truthy(params.get("matchCase", True))
	)

	fail_if_unfilled = _truthy(params.get("failIfUnfilled", True))
	if fail_if_unfilled and result["unfilled"]:
		raise ValueError(
			"These placeholders were not found in the document: %s. "
			"A placeholder split across formatting runs will not match - retype it "
			"in one go with uniform formatting." % ", ".join(result["unfilled"])
		)
	return result


def get_text(params, ctx):
	return {"text": gdocs.get_text(params["document"])}


def fill_branded_template(params, ctx):
	"""Fill a copy of a branded ONE-FM template from content: title, title_ar, intro, intro_ar, sections and items.

	failIfUnmatched is off by default; with screenshots set, each step naming a route gets a sandbox screenshot in its row.
	"""
	content = params.get("content")
	if isinstance(content, str):
		content = json.loads(content or "{}")
	if not isinstance(content, dict):
		raise ValueError("fillBrandedTemplate 'content' must be a JSON object with title / sections / items")
	screenshots = params.get("screenshots")
	if isinstance(screenshots, str):
		screenshots = json.loads(screenshots or "{}")

	hosted = []
	try:
		if screenshots:
			_capture_step_screenshots(params["document"], content, screenshots, ctx, hosted)
		result = gdocs.fill_branded_template(params["document"], content)
	finally:
		# Docs keeps its own copy of each image, so the public files do not outlive the fill.
		for file_id in hosted:
			gdrive.discard_public_image(file_id)

	if _truthy(params.get("failIfUnmatched", False)) and result["unmatched"]:
		raise ValueError(
			"These targets were not found in the document: %s. "
			"The template may have been reworded, or this document type does "
			"not have that section." % ", ".join(result["unmatched"])
		)
	return result


def _capture_step_screenshots(document_id, content, settings, ctx, hosted):
	"""Give each step that names a route a hosted screenshot, or the reason it has none, and list the hosted file ids.

	The picture is taken in the sandbox: a path on its test site, or an https address as a public page opened signed out.
	"""
	from processa.agents_sandbox.sandbox.ops import sandbox_dispatch

	missing = [key for key in _SCREENSHOT_SETTINGS if not str(settings.get(key) or "").strip()]
	if missing:
		raise ValueError(f"fillBrandedTemplate 'screenshots' needs {', '.join(missing)}.")
	folder = gdrive.parent_folder(document_id)
	unreachable = ""
	for number, item in enumerate(content.get("items") or [], start=1):
		route = str((item or {}).get("route") or "").strip()
		if not route:
			continue
		if unreachable:
			item["screenshot_error"] = unreachable
			continue
		answer = sandbox_dispatch(
			"browser_snapshot",
			settings["target_app"],
			settings["git_branch"],
			f"Manual screenshots for {settings['session']}",
			{
				"run_id": settings["run_id"],
				"url": route,
				"role": settings["role"],
				"selector": str(item.get("element") or "").strip(),
				"callout": number,
			},
			instance=ctx.get("instance"),
			session_key=settings["session"],
		)
		response = answer.get("response") or {}
		shot = response.get("screenshot_base64")
		if not answer.get("ok"):
			# The sandbox did not answer at all, so the remaining steps are not waited for one by one.
			unreachable = item["screenshot_error"] = str(answer.get("error") or "the sandbox gave no answer")
			continue
		if not shot:
			item["screenshot_error"] = str(response.get("error") or "the sandbox returned no screenshot")
			continue
		image = gdrive.upload_public_image(folder, f"step-{number}.jpg", base64.b64decode(shot))
		hosted.append(image["id"])
		item["screenshot"] = image["url"]
		if response.get("element_missing"):
			item["screenshot_error"] = f"{response['element_missing']}; the page is shown without a box"
