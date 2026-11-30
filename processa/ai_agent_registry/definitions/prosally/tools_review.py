"""ProsAlly answers without a redraw: diagnose an error, compare with a spec, tidy the layout, type plain tasks, edit the diagram."""

import re



DIAGNOSE_ERROR_CHARS = 3000
DIAGNOSE_ELEMENT_CHARS = 1500
DIAGNOSE_MAX_ELEMENTS = 5
DIAGNOSE_ORIGINS = frozenset({"map", "server_script", "unknown"})

IR_SKIPPED_TAGS = frozenset({"laneSet", "extensionElements", "incoming", "outgoing", "documentation"})


DI_ELEMENT = re.compile(
	r'(?P<open><(?P<tag>bpmndi:BPMN(?:Shape|Edge))\b[^>]*?\bbpmnElement="(?P<id>[^"]+)"[^>]*>)(?P<body>.*?)(?P<close></(?P=tag)>)',
	re.S,
)
LABEL = re.compile(r"<bpmndi:BPMNLabel\b.*?</bpmndi:BPMNLabel>", re.S)
COMPILED_POOL = "Participant_1"


LANE_MOVE_VERBS = r"\b(?:move|put|bring|shift|place|drag|relocate)\b"
NONE_TASK_KEPT_ATTRIBUTES = ("id", "name", "default")
NONE_TASK_KEPT_CHILDREN = ("incoming", "outgoing", "documentation")


