# Copyright (c) 2026, one-fm and contributors
"""The ProsAlly Libraries box gets 'ProsAlly: Lib Step Context', which builds the step context from a saved map.

A site without the ProsAlly map is left alone, and a second run changes nothing.
"""

from processa.patches.v1_0 import prosally_replies_move_to_library

LIBRARY = "ProsAlly: Lib Step Context"


def execute():
	prosally_replies_move_to_library.execute(LIBRARY, "prosally_lib_step_context.py", (), "")
