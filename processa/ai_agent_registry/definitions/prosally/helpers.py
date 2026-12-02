"""ProsAlly's map Server Script functions and the model, XML and confirmation basics its tools share."""

import re
from xml.etree import ElementTree as ET


from processa.ai_agent_registry.doctype.ai_agent_configuration.ai_agent_configuration import get_agent_config
from processa.processa_engine.agent_runtime.llm_factory import get_llm_adapter_from_settings
from processa.processa_engine.dispatch.attachments import with_attachments
from processa.processa_engine.agent_runtime.turn_state import run_sync

AGENT_ID = "prosally_agent"

NS = {
	"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL",
	"bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
	"dc": "http://www.omg.org/spec/DD/20100524/DC",
	"di": "http://www.omg.org/spec/DD/20100524/DI",
	"spiffworkflow": "http://spiffworkflow.org/bpmn/schema/1.0/core",
	"custom": "http://custom/text-style",
	"camunda": "http://camunda.org/schema/1.0/bpmn",
}

DIAGRAM_REPLIES = ("BPMN_MODIFIED", "BPMN_GENERATED")
IR_NODE_TYPES = frozenset(
	{
		"startEvent",
		"endEvent",
		"intermediateThrowEvent",
		"intermediateCatchEvent",
		"task",
		"userTask",
		"scriptTask",
		"serviceTask",
		"manualTask",
		"businessRuleTask",
		"exclusiveGateway",
		"parallelGateway",
		"inclusiveGateway",
		"subProcess",
		"callActivity",
	}
)
DIAGRAM_VERSION_SUFFIX = re.compile(r"\s+-\s+v\d+\s*$", re.I)
MEMORY_NOTES_LIMIT = 8
MEMORY_BACKEND = "direct_api"
DMS_SOURCES_LIMIT = 4


def prosally_config() -> dict:
	"""ProsAlly's resolved agent configuration."""
	cfg = get_agent_config(AGENT_ID) or {}
	cfg.setdefault("agent_id", AGENT_ID)
	return cfg


def complete_sub_prompt(
	cfg: dict, sub_id: str, user: str, system: str | None = None, max_tokens=None, files: list | None = None
) -> str:
	"""One model call with a sub-prompt as the system prompt, returning the reply text.

	files are the turn's attachments: images go with the prompt, text files are added to it."""
	stage = (cfg.get("sub_prompts") or {}).get(sub_id) or {}
	if system is None:
		system = stage.get("prompt") or ""
	kwargs = {"system": system, **with_attachments(user, files)}
	if max_tokens:
		kwargs["max_tokens"] = max_tokens
	stage_cfg = {
		**cfg,
		"effort": stage.get("effort") or cfg.get("effort"),
		"stage": f"{cfg.get('name') or AGENT_ID} / {sub_id}",
	}
	return run_sync(get_llm_adapter_from_settings(stage_cfg).complete(**kwargs)).text


def document_sources_line(documents: list, lead: str) -> str:
	"""A line naming up to DMS_SOURCES_LIMIT distinct documents by code, title and type."""
	named = []
	for d in documents:
		label = " - ".join(filter(None, (d.get("document_code"), d.get("title")))) + f" ({d.get('document_type')})"
		if label not in named:
			named.append(label)
	return f"{lead}: " + "; ".join(named[:DMS_SOURCES_LIMIT])


def quoted(name: str) -> str:
	return '"' + name + '"'


def register_namespaces() -> None:
	for prefix, uri in NS.items():
		ET.register_namespace(prefix, uri)
