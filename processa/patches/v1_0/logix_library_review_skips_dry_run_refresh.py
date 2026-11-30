# Copyright (c) 2026, one-fm and contributors
"""Apply the library dry-run skip to Logix's Review Script on sites where the first patch found the Python block form."""

from processa.patches.v1_0 import logix_library_script_contract


def execute():
	logix_library_script_contract._edit_review_script()
