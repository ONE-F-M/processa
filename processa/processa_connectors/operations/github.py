# Copyright (c) 2026, one-fm and contributors
"""GitHub connector handlers. post_pr_comment puts the Testing Agent's verdict on a pull request as one issue comment.

It only ever creates or edits that one comment. It never calls a review endpoint, so it cannot submit, approve or dismiss a review:
the human reviewer reads the evidence and requests changes if needed.
"""

import base64
import json
import re
from urllib.parse import quote

import frappe
import requests

from processa.processa_connectors.operations import http as http_ops

API = "https://api.github.com"
# A comment may only go on a pull request of these owners, so a model cannot aim the token at someone else's repository.
ALLOWED_OWNERS = ("ONE-F-M",)
MAX_BODY = 60000  # GitHub refuses a comment over 65,536 characters
CELL_LIMIT = 300  # a one-line cell: the routing line and the summary
CRITERION_LIMIT = 1000
EVIDENCE_LIMIT = 1500  # what happened, for a Pass or a Fail
REASON_LIMIT = 600  # what happened, for a Could not test
CHECKED_LIMIT = 800
FAILING_LIMIT = 1500
MIN_EVIDENCE = 300  # a section is cut no shorter than this when the comment is too long
_PR_URL = re.compile(r"\Ahttps://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)/pull/(\d+)/?\Z")
_RESULTS = ("Pass", "Fail", "Could not test")
_KIND_TEXT = {
	"environment": "the test site was not ready, for example data it needs was missing",
	"not_testable": "this cannot be tested in the sandbox",
	"agent_failure": "the test run did not produce a check that proves it",
}


class GitHubCommentError(Exception):
	"""A comment that was refused or could not be posted, with a reason the caller can act on."""


def _cell(text, limit=CELL_LIMIT):
	text = re.sub(r"\s+", " ", str(text or "")).strip().replace("|", "\\|")
	return text if len(text) <= limit else text[: limit - 1] + "…"


def _criterion_id(criterion):
	match = re.match(r"^\s*(AC\s*\d+)", str(criterion or ""), re.I)
	return re.sub(r"\s+", "", match.group(1)).upper() if match else _cell(criterion, 40)


def _safe(text, limit):
	"""Model-written text made safe for a comment: cut to limit, tags cannot close a block, an @name cannot notify anyone.
	Line breaks are kept."""
	text = re.sub(r"\n{3,}", "\n\n", str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip())
	if len(text) > limit:
		text = text[: limit - 1].rstrip() + "…"
	text = text.replace("<", "&lt;").replace(">", "&gt;")
	return re.sub(r"(?<![\w`])@(?=[A-Za-z0-9])", "@​", text)


def _fence(text):
	"""text as a code block whose fence is longer than any run of backticks inside it."""
	longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
	ticks = "`" * max(3, longest + 1)
	return f"{ticks}\n{text}\n{ticks}"


def _result(v):
	return v.get("result") if v.get("result") in _RESULTS else "Could not test"


def _limit_for(v):
	return REASON_LIMIT if _result(v) == "Could not test" else EVIDENCE_LIMIT


def _clock(seconds):
	"""m:ss for a time in the video."""
	try:
		total = max(0, int(float(seconds)))
	except (TypeError, ValueError):
		return "?"
	return f"{total // 60}:{total % 60:02d}"


def _how_checked(how):
	"""Whether a criterion was checked in the UI or through the API, and where in the video each UI assertion is. "" when unknown."""
	if not isinstance(how, dict) or how.get("kind") not in ("ui", "api"):
		return ""
	if how["kind"] == "api":
		return "Checked through the API; no video."
	rows = [a for a in (how.get("assertions") or []) if isinstance(a, dict) and a.get("assertion")]
	if not rows:
		return "Checked in the UI. The spec did not say where in the video."
	return "Checked in the UI. Time in the video:\n" + "\n".join(f"- {_clock(a.get('t_start'))} {str(a['assertion']).strip()}" for a in rows[:20])


def _section(v, evidence_limit):
	"""One criterion as an expandable block: the criterion, what was checked, what happened, the failing assertion, the video."""
	result = _result(v)
	criterion = str(v.get("criterion") or "")
	title = re.sub(r"^\s*AC\s*\d+\s*[:.)\-|]?\s*", "", re.sub(r"\s+", " ", criterion)).strip()
	lines = [
		f"<details><summary>{_safe(_criterion_id(criterion), 40)} · {result} · {_safe(title, 100)}</summary>",
		"",
	]
	lines += ["**Criterion**", "", _safe(criterion, CRITERION_LIMIT), ""]
	checked = v.get("checked")
	if isinstance(checked, (list, tuple)):
		checked = "\n".join(f"- {str(item).strip()}" for item in checked if str(item or "").strip())
	if str(checked or "").strip():
		lines += ["**Checked**", "", _safe(checked, CHECKED_LIMIT), ""]
	how = _how_checked(v.get("how_checked"))
	if how:
		lines += ["**How it was checked**", "", _safe(how, CHECKED_LIMIT), ""]
	text = (
		(v.get("reason") or v.get("evidence"))
		if result == "Could not test"
		else (v.get("evidence") or v.get("reason"))
	)
	if str(text or "").strip():
		lines += ["**What happened**", "", _safe(text, evidence_limit), ""]
	kind = _KIND_TEXT.get(v.get("reason_kind"))
	if kind:
		lines += [f"**Why it could not be tested:** {kind}.", ""]
	failing = str(v.get("failing_assertion") or "").strip()
	if failing and result == "Fail":
		lines += ["**Failing assertion**", "", _fence(failing[:FAILING_LIMIT]), ""]
	if v.get("video_url"):
		lines += ["**Video**", "", str(v["video_url"]).strip(), ""]
	lines.append("</details>")
	return "\n".join(lines)


def render_comment(summary, routing_reason, verdict, run_id=""):
	"""The comment text: a first line 'Acceptance test: X of Y criteria passed'; the routing line; a table of criterion id and result;
	then one expandable section per criterion with the full criterion, what was checked, what happened, the failing assertion and
	the video URL on its own line. A comment over MAX_BODY is shortened by cutting the longest sections first, and says so. No traces
	are linked."""
	rows = [v for v in verdict if isinstance(v, dict)]
	passed = len([v for v in rows if v.get("result") == "Pass"])
	head = [f"Acceptance test: {passed} of {len(rows)} criteria passed", ""]
	# When the criteria were triaged, count only the testable ones (ui, api) and say how many could not be tested here.
	skipped = [v for v in rows if v.get("triage_label") and v["triage_label"] not in ("ui", "api")]
	if skipped:
		testable = len(rows) - len(skipped)
		head[0] = f"Acceptance test: {passed} of {testable} testable criteria passed, {len(skipped)} not testable here"
	if routing_reason:
		head += [f"Routing: {_cell(routing_reason, 400)}", ""]
	if summary:
		head += [_cell(summary, 600), ""]
	head += ["| Criterion | Result |", "|---|---|"]
	head += [f"| {_criterion_id(v.get('criterion'))} | {_result(v)} |" for v in rows]
	marker = f"<!-- testing-agent run:{re.sub(r'[^A-Za-z0-9_-]', '', str(run_id))} -->" if run_id else ""
	limits = [_limit_for(v) for v in rows]
	sections = [_section(v, limit) for v, limit in zip(rows, limits, strict=True)]
	fixed = len("\n".join(head)) + len(marker) + 200
	total = fixed + sum(len(s) + 2 for s in sections)
	while total > MAX_BODY:
		cuttable = [i for i, limit in enumerate(limits) if limit > MIN_EVIDENCE]
		if not cuttable:
			break
		longest = max(cuttable, key=lambda i: len(sections[i]))
		limits[longest] = max(MIN_EVIDENCE, limits[longest] // 2)
		total -= len(sections[longest])
		sections[longest] = _section(rows[longest], limits[longest])
		total += len(sections[longest])
	shortened = len([1 for v, limit in zip(rows, limits, strict=True) if limit < _limit_for(v)])
	lines = [*head, ""]
	if shortened:
		lines += [f"({shortened} sections shortened to fit GitHub's comment size limit)", ""]
	for section in sections:
		lines += [section, ""]
	body = "\n".join(lines).rstrip()
	room = MAX_BODY - len(marker) - 40
	if len(body) > room:
		body = body[:room] + "\n\n(comment shortened)"
	return body + (f"\n\n{marker}" if marker else "")


CONNECTOR = "github"


def _token():
	"""The token the comment is posted with. When the github connector signs in as the GitHub App (Auth Type GitHub App JSON), it is the
	App's installation token, and a missing or refused key fails the call: it never falls back to a personal token. Otherwise it is the
	connector's Auth Secret when it is enabled with Bearer Token auth, else the GitHub Token in Processa Settings."""
	row = frappe.db.get_value("BPMN Connector", CONNECTOR, ["enabled", "auth_type"], as_dict=True)
	if row and row.enabled and row.auth_type == "GitHub App JSON":
		from processa.processa_connectors import manifest

		try:
			return http_ops._github_app_token(manifest.get_execution_spec(CONNECTOR, "post_pr_comment"))
		except http_ops.ConnectorHTTPError as e:
			raise GitHubCommentError(str(e)) from e
	if row and row.enabled and row.auth_type == "Bearer Token":
		secret = (frappe.get_doc("BPMN Connector", CONNECTOR).get_password("auth_secret", raise_exception=False) or "").strip()
		if secret:
			return secret
	token = frappe.get_cached_doc("Processa Settings").get_password("github_token", raise_exception=False) or ""
	if not token:
		raise GitHubCommentError("No GitHub token: set the Auth Secret on the github connector, or the GitHub Token in Processa Settings.")
	return token


def _call(method, url, token, payload=None):
	response = requests.request(
		method, url, timeout=30, json=payload,
		headers={**http_ops.github_headers(), "Authorization": f"Bearer {token}"},
	)
	if response.status_code >= 300:
		raise GitHubCommentError(f"GitHub answered {response.status_code} for {method} {url.replace(API, '')}: {response.text[:200]}")
	return response.json()


def _existing_comment(base, marker, token):
	"""The comment this run already posted (found by its hidden marker), so a rerun edits it rather than adding a second."""
	for page in range(1, 6):
		batch = _call("GET", f"{base}/comments?per_page=100&page={page}", token)
		for comment in batch:
			if marker in (comment.get("body") or ""):
				return comment
		if len(batch) < 100:
			break
	return None


def post_pr_comment(params, ctx):
	"""Post (or update) the verdict comment on a pull request. params: pr_url, verdict (a list of criterion/result/evidence/video_url),
	summary, routing_reason, run_id. Returns the comment's url and id."""
	match = _PR_URL.match(str(params.get("pr_url") or "").strip())
	if not match:
		raise GitHubCommentError("pr_url must be a https://github.com/<owner>/<repo>/pull/<number> link.")
	owner, repo, number = match.groups()
	if owner not in ALLOWED_OWNERS:
		raise GitHubCommentError(f"Comments are only posted on pull requests of {', '.join(ALLOWED_OWNERS)}, not {owner}.")
	verdict = params.get("verdict")
	if isinstance(verdict, str):
		try:
			verdict = json.loads(verdict)
		except ValueError:
			raise GitHubCommentError("verdict must be a JSON list.") from None
	if not isinstance(verdict, list) or not verdict:
		raise GitHubCommentError("verdict is required: a list with one entry per criterion.")
	run_id = re.sub(r"[^A-Za-z0-9_-]", "", str(params.get("run_id") or ""))
	body = render_comment(params.get("summary"), params.get("routing_reason"), verdict, run_id)
	token = _token()
	base = f"{API}/repos/{owner}/{repo}/issues/{number}"
	existing = _existing_comment(base, f"<!-- testing-agent run:{run_id} -->", token) if run_id else None
	if existing:
		done = _call("PATCH", f"{API}/repos/{owner}/{repo}/issues/comments/{existing['id']}", token, {"body": body})
	else:
		done = _call("POST", f"{base}/comments", token, {"body": body})
	return {"comment_url": done.get("html_url"), "comment_id": done.get("id"), "updated": bool(existing)}


_NAME = re.compile(r"\A[A-Za-z0-9._-]+\Z")


def _contents(params, path):
	"""GET repos/<owner>/<repo>/<path> with the optional ref; owner and repo must be plain names."""
	owner, repo = str(params.get("owner") or "").strip(), str(params.get("repo") or "").strip()
	if not (_NAME.match(owner) and _NAME.match(repo)):
		raise GitHubCommentError("owner and repo must be plain GitHub names.")
	ref = str(params.get("ref") or "").strip()
	return _call("GET", f"{API}/repos/{owner}/{repo}/{path}" + (f"?ref={quote(ref, safe='')}" if ref else ""), _token())


def _text(data):
	if data.get("encoding") != "base64":
		raise GitHubCommentError(f"{data.get('path')} is too large for GitHub to return its content.")
	return base64.b64decode(data.get("content") or "").decode("utf-8", errors="replace")


def get_readme(params, ctx):
	"""The repository's README: its path and decoded text."""
	data = _contents(params, "readme")
	return {"path": data.get("path"), "text": _text(data)}


def get_file(params, ctx):
	"""A file's decoded text, size and link, or the entry names when the path is a directory."""
	data = _contents(params, f"contents/{quote(str(params.get('path') or '').strip().strip('/'), safe='/')}")
	if isinstance(data, list):
		return {"entries": [entry.get("name") for entry in data]}
	return {"text": _text(data), "size": data.get("size"), "html_url": data.get("html_url")}
