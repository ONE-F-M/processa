# Copyright (c) 2026, one-fm and contributors
"""The 'ProsAlly: Lib Step Context' library script exists; its task is drawn on the canvas, not by this patch."""

from processa.patches.v1_0.logix_helpers_move_to_libraries import DATA, _ensure_library

LIBRARY = "ProsAlly: Lib Step Context"


def execute():
	_ensure_library(LIBRARY, (DATA / "prosally_lib_step_context.py").read_text())
