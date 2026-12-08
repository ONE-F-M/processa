"""A live model for the sandbox, through Processa: the sandbox site sends one model call, Processa makes it with a key that never leaves
Processa, and the answer goes back. The model is the one the agent names, if its AI Model is marked Allow In Sandbox; a call that names none
uses the staging config's sandbox_model_proxy_model, and with neither nothing is made. Each call needs the signed session of a running sandbox Job. Limits: calls per session, tokens per call, tokens per day, size of the request."""

import asyncio
import dataclasses
import json

import frappe

MAX_BODY_BYTES = 200_000
MAX_TOOLS = 30
DAY_SECONDS = 86_400
LOGGER = "sandbox_model_proxy"


class ProxyRefused(Exception):
	"""A call the proxy will not make; the message is for the sandbox's log."""


def _limit(name: str, default: int) -> int:
	return int(frappe.conf.get(f"sandbox_model_proxy_{name}") or default)


def _spend(key: str, amount: int, ceiling: int, window: int, what: str) -> None:
	"""Add amount to a counter that resets after window seconds; refuse when it is already at the ceiling."""
	used = int(frappe.cache.get_value(key) or 0)
	if used >= ceiling:
		raise ProxyRefused(f"The sandbox model limit for {what} is used up ({ceiling}).")
	frappe.cache.set_value(key, used + amount, expires_in_sec=window)


def check(session, body: dict) -> dict:
	"""The validated request, or ProxyRefused. Counts one call against the session."""
	asked = str(body.get("model") or "").strip()
	model = asked or frappe.conf.get("sandbox_model_proxy_model")
	if not model:
		raise ProxyRefused("No live model is set up for the sandbox.")
	if asked and not frappe.db.get_value("AI Model", asked, "allow_in_sandbox"):
		raise ProxyRefused("That model is not allowed in the sandbox.")
	system, transcript, tools = body.get("system"), body.get("transcript"), body.get("tools") or []
	if not isinstance(system, str) or not isinstance(transcript, list) or not transcript or not isinstance(tools, list):
		raise ProxyRefused("The request needs system text, a transcript and a tool list.")
	if len(tools) > MAX_TOOLS or any(not isinstance(t, dict) or not t.get("name") for t in tools):
		raise ProxyRefused(f"At most {MAX_TOOLS} tools, each with a name.")
	if len(json.dumps(body, default=str)) > MAX_BODY_BYTES:
		raise ProxyRefused("The request is too large.")
	_spend(f"sandbox_model_proxy:calls:{session.name}", 1, _limit("calls_per_session", 30), DAY_SECONDS, "calls in this session")
	_spend(f"sandbox_model_proxy:day:{frappe.utils.today()}", 0, _limit("tokens_per_day", 300_000), DAY_SECONDS, "tokens today")
	cap = _limit("max_tokens", 2048)
	return {"model": model, "system": system, "transcript": transcript, "tools": tools, "max_tokens": min(int(body.get("max_tokens") or cap), cap)}



def _adapter(model: str):
	from processa.processa_engine.agent_runtime import llm_factory

	row = frappe.db.get_value("AI Model", model, ["provider", "enable_model", "model_api_name"], as_dict=True)
	if not row or not row.enable_model:
		raise ProxyRefused("The sandbox model is missing or switched off.")
	kind = llm_factory.adapter_for_provider(row.provider)
	key = llm_factory.model_api_key(model)
	if not kind or not key:
		raise ProxyRefused("The sandbox model has no provider adapter or no key.")
	# The provider is asked for the model's API name, as the engine does; the record's own name is only a label.
	return llm_factory.get_llm_adapter(kind, row.model_api_name or model, key)


def step(session, body: dict) -> dict:
	"""One model call for the sandbox, as the dict of a StepResult. Tools are described only: nothing is executed here."""
	from processa.processa_engine.agent_runtime.llm_types import ToolSpec

	request = check(session, body)
	tools = [
		ToolSpec(fn=lambda **_k: None, name=t["name"], description=t.get("description", ""), parameters=t.get("parameters") or {},
			required=t.get("required") or [], human=True)
		for t in request["tools"]
	]
	result = asyncio.run(_adapter(request["model"]).step(request["system"], request["transcript"], tools=tools or None, max_tokens=request["max_tokens"]))
	used = int(result.prompt_tokens or 0) + int(result.completion_tokens or 0)
	_spend(f"sandbox_model_proxy:day:{frappe.utils.today()}", used, 1 << 60, DAY_SECONDS, "tokens today")
	frappe.logger(LOGGER).info(f"session={session.name} model={request['model']} tokens={used} tools={len(tools)}")
	return dataclasses.asdict(result)
