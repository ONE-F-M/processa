# Copyright (c) 2026, one-fm and contributors
"""Sites that already have the rename scripts get the queued rename and its job and status scripts."""

from processa.patches.v1_0 import docu_rename_doctype_scripts


def execute():
	docu_rename_doctype_scripts.execute()
