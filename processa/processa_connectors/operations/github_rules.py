# Copyright (c) 2026, one-fm and contributors
"""GitHub connector handler check_pr_rules: the house rules that apply to the lines a pull request adds.

Advisory only. It reads the pull request's files and never posts, reviews or approves anything.
"""

import json
import re

from processa.processa_connectors.operations import github as gh

PAGE_SIZE = 100
MAX_PAGES = 10
MAX_HITS = 200

_PY = re.compile(r"\.py\Z")
_JS = re.compile(r"\.(js|mjs|cjs|vue)\Z")
_TEST_FILE = re.compile(r"(^|/)(test_[^/]+\.py|[^/]+\.test\.(m?js|ts))\Z")
_SKIP = re.compile(r"@(unittest\.skip|pytest\.mark\.skip)|\bskipTest\(|\b(test|it|describe)\.skip\(|\bxit\(")

# (rule, files the rule reads, text an added line matches; None means the file is deleted)
TRIGGERS = (
	("D1", _PY, re.compile(r"frappe\.db\.sql\(")),
	("D5", _PY, re.compile(r"frappe\.db\.commit\(")),
	("D3", _PY, re.compile(r"ignore_permissions\s*=\s*True")),
	("E7", _JS, re.compile(r"\bconsole\.log\b|\bdebugger\b")),
	("B9", _TEST_FILE, None),
	("B9", _TEST_FILE, _SKIP),
	("B9", _PY, re.compile(r"#\s*noqa\b")),
	("B9", _JS, re.compile(r"eslint-disable")),
)
_HUNK = re.compile(r"\A@@ -\d+(?:,\d+)? \+(\d+)")


def _added_lines(patch):
	"""[(line number in the new file, text)] for each line a patch adds."""
	added, number = [], 0
	for line in patch.split("\n"):
		hunk = _HUNK.match(line)
		if hunk:
			number = int(hunk.group(1))
		elif line.startswith("+"):
			added.append((number, line[1:]))
			number += 1
		elif line.startswith(" "):
			number += 1
	return added


def _hits_in(path, patch, status):
	hits = []
	added = _added_lines(patch)
	for rule, files, text in TRIGGERS:
		if not files.search(path):
			continue
		if text is None:
			if status == "removed":
				hits.append({"rule": rule, "file": path, "line": None, "text": "test file deleted"})
			continue
		hits += [{"rule": rule, "file": path, "line": n, "text": line.strip()} for n, line in added if text.search(line)]
	return hits


def _read_files(owner, repo, number, token):
	"""(the pull request's files, True when more pages were left unread)."""
	files = []
	for page in range(1, MAX_PAGES + 1):
		batch = gh._call("GET", f"{gh.API}/repos/{owner}/{repo}/pulls/{number}/files?per_page={PAGE_SIZE}&page={page}", token)
		files += batch
		if len(batch) < PAGE_SIZE:
			return files, False
	return files, True


def check_pr_rules(params, ctx):
	"""Check the lines a pull request adds against the rule triggers. params: pr_url. Returns rule_checks, a JSON string."""
	owner, repo, number = gh.pr_parts(params.get("pr_url"))
	files, unread = _read_files(owner, repo, number, gh._token())
	hits, not_checked, applied = [], [], False
	for f in files:
		path, status, patch = f.get("filename") or "", f.get("status"), f.get("patch")
		if not any(files_re.search(path) for _rule, files_re, _text in TRIGGERS):
			continue
		applied = True
		if patch is None and status != "removed" and f.get("changes"):
			not_checked.append(path)
		else:
			hits += _hits_in(path, patch or "", status)
	checks = {"applied": applied, "hits": hits[:MAX_HITS], "hit_count": len(hits), "not_checked": not_checked, "files_unread": unread}
	return {"rule_checks": json.dumps(checks), "hit_count": len(hits)}
