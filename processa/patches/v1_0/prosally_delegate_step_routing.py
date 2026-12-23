"""The delegate_step script replies to the designer and the prompt names the route to the tool."""

from processa.patches.v1_0 import add_prosally_delegate_step_tool


def execute():
	add_prosally_delegate_step_tool.execute()
