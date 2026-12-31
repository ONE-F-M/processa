# Copyright (c) 2026, one-fm and contributors
"""Refreshes ProsAlly's step context library and approves it on the agent's map again."""

import frappe

from processa.patches.v1_0 import prosally_step_context_library
from processa.patches.v1_0.prosally_sends_a_script_step_to_logix import approve_scripts
from processa.patches.v1_0.seed_prosally_baseline_suite import AGENT_ID


def execute():
	agent, process_model = frappe.db.get_value(
		"AI Agent Configuration", {"agent_id": AGENT_ID}, ["name", "process_model"]
	) or (None, None)
	if not agent:
		return
	prosally_step_context_library.execute()
	if process_model:
		approve_scripts(process_model)
