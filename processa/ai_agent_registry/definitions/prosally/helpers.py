"""ProsAlly's map Server Script functions and the model, XML and confirmation basics its tools share."""

from xml.etree import ElementTree as ET

NS = {
	"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL",
	"bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
	"dc": "http://www.omg.org/spec/DD/20100524/DC",
	"di": "http://www.omg.org/spec/DD/20100524/DI",
	"spiffworkflow": "http://spiffworkflow.org/bpmn/schema/1.0/core",
	"custom": "http://custom/text-style",
	"camunda": "http://camunda.org/schema/1.0/bpmn",
}


def register_namespaces() -> None:
	for prefix, uri in NS.items():
		ET.register_namespace(prefix, uri)
