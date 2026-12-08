"""A model client that answers with one fixed reply and never calls a provider.

It is for the sandbox image only: the image sets SANDBOX_MODEL_STUB=1 in its own environment. Nothing on a site can turn it on (not
site config, not a setting, not a DocType field), so a normal site always talks to its real provider."""

import asyncio
import hashlib
import hmac
import json
import os
import time

from processa.processa_engine.agent_runtime.llm_base import BaseLLMAdapter
from processa.processa_engine.agent_runtime.llm_types import StepResult, StepToolCall

ENV_VAR = "SANDBOX_MODEL_STUB"
FIXED_REPLY = "Sandbox stub reply: there is no model in the sandbox."


def stub_enabled() -> bool:
	return os.environ.get(ENV_VAR) == "1"


class StubAdapter(BaseLLMAdapter):
	"""Every call returns FIXED_REPLY and asks for no tools."""

	async def step(self, system, transcript, tools=None, max_tokens=16384, **kwargs) -> StepResult:
		return StepResult(content=FIXED_REPLY)


PROXY_FILE_VAR = "SANDBOX_MODEL_PROXY_FILE"
PROXY_TIMEOUT_SECONDS = 120


def proxy_settings() -> dict | None:
	"""{url, session, key} from the file the sandbox Job session wrote, or None. Like the stub, only the image can name that file,
	and the file exists only for a run that asked for a live model."""
	path = os.environ.get(PROXY_FILE_VAR)
	if not path:
		return None
	try:
		with open(path) as fh:
			found = json.load(fh)
	except (OSError, ValueError):
		return None
	return found if isinstance(found, dict) and all(found.get(k) for k in ("url", "session", "key")) else None


class ProxyAdapter(StubAdapter):
	"""One live model call through Processa, signed with the sandbox session key. A call Processa refuses, or cannot be reached,
	answers like the stub with the reason added, so the test goes on and the reason shows."""

	def __init__(self, settings: dict, model: str = ""):
		self.settings = settings
		self.model = model

	def _post(self, payload: dict) -> dict:
		import requests

		raw = json.dumps({**payload, "session": self.settings["session"], "ts": time.time()}, default=str).encode()
		signature = hmac.new(self.settings["key"].encode(), raw, hashlib.sha256).hexdigest()
		reply = requests.post(self.settings["url"], data=raw, headers={"X-Signature": signature, "Content-Type": "application/json"},
			timeout=PROXY_TIMEOUT_SECONDS)
		return reply.json().get("message") or {}

	async def step(self, system, transcript, tools=None, max_tokens=16384, **kwargs) -> StepResult:
		described = [{"name": t.name, "description": t.description, "parameters": t.parameters, "required": t.required} for t in tools or []]
		try:
			answer = await asyncio.to_thread(self._post, {"system": system, "transcript": transcript, "tools": described, "max_tokens": max_tokens,
				"model": self.model})
		except Exception as error:
			return StepResult(content=f"{FIXED_REPLY} (live model not reached: {type(error).__name__})")
		if not answer.get("accepted") or not isinstance(answer.get("step"), dict):
			return StepResult(content=f"{FIXED_REPLY} (live model refused: {answer.get('error') or 'not accepted'})")
		got = answer["step"]
		calls = [StepToolCall(id=c["id"], name=c["name"], arguments=c.get("arguments") or {}, thought_signature=c.get("thought_signature", ""))
			for c in got.get("tool_calls") or []]
		return StepResult(content=got.get("content", ""), tool_calls=calls, prompt_tokens=got.get("prompt_tokens", 0),
			completion_tokens=got.get("completion_tokens", 0), thinking=got.get("thinking") or [])


def stub_adapter(model: str = "") -> BaseLLMAdapter:
	"""What a sandbox site's model call goes to: the proxy when the run set one up (asking for the agent's own model), else the stub."""
	from processa.agents_sandbox import baseline

	settings = proxy_settings()
	return ProxyAdapter(settings, "" if model == baseline.MODEL else model or "") if settings else StubAdapter()
