"""A model client that answers with one fixed reply and never calls a provider.

It is for the sandbox image only: the image sets SANDBOX_MODEL_STUB=1 in its own environment. Nothing on a site can turn it on (not
site config, not a setting, not a DocType field), so a normal site always talks to its real provider."""

import os

from processa.processa_engine.agent_runtime.llm_base import BaseLLMAdapter
from processa.processa_engine.agent_runtime.llm_types import StepResult

ENV_VAR = "SANDBOX_MODEL_STUB"
FIXED_REPLY = "Sandbox stub reply: there is no model in the sandbox."


def stub_enabled() -> bool:
	return os.environ.get(ENV_VAR) == "1"


class StubAdapter(BaseLLMAdapter):
	"""Every call returns FIXED_REPLY and asks for no tools."""

	async def step(self, system, transcript, tools=None, max_tokens=16384, **kwargs) -> StepResult:
		return StepResult(content=FIXED_REPLY)
