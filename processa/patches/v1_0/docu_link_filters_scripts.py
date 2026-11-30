# Copyright (c) 2026, one-fm and contributors
"""Docu keeps link_filters on a Link field, with no backend code.

'Docu: Link Filters' (docu_link_filters) is the API script DocuCanvas calls to check, save and read them. 'Docu: Lib
Schema' on the Docu map reads, diffs and validates the attribute for the agent. A site that has either is brought up to
date, and a second run changes nothing.
"""

from pathlib import Path

from processa.patches.v1_0.logix_helpers_move_to_libraries import _ensure_library

DATA = Path(__file__).parent / "data"
SCRIPTS = {
	"Docu: Link Filters": "docu_link_filters.py",
	"Docu: Lib Schema": "docu_lib_schema.py",
}


def execute():
	for name, file_name in SCRIPTS.items():
		_ensure_library(name, (DATA / file_name).read_text())
