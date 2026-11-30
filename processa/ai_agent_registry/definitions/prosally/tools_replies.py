"""ProsAlly's replies that say what a redraw changed, or why nothing changed."""

import re



# Element kinds a request can rule out ("no script tasks"), and the BPMN tags each one covers.
NO_ELEMENT_KINDS = {
	"script task": ("scriptTask",),
	"service task": ("serviceTask",),
	"user task": ("userTask",),
	"gateway": ("exclusiveGateway", "parallelGateway", "inclusiveGateway", "eventBasedGateway"),
	"decision": ("exclusiveGateway", "inclusiveGateway", "eventBasedGateway"),
	"lane": ("lane",),
	"timer": ("timerEventDefinition",),
	"sub-process": ("subProcess",),
}
RULE_OUT = r"\b(?:no|without|avoid|never (?:use|add)|do not (?:use|add)|don'?t (?:use|add))\s+(?:any\s+|new\s+|extra\s+)?"
ONLY_WHAT_IS_NAMED = re.compile(
	r"\b(?:do not|don'?t|never)\s+(?:change|touch|modify|move|alter)\s+(?:anything|any other|the rest|other)"
	r"|\bnothing else\b|\bleave (?:the rest|everything else)\b|\bonly (?:change|edit|update|rename|add|remove)\b",
	re.I,
)
ASKS_FOR_A_GATEWAY = re.compile(
	r"\b(?:gateway|decision|condition|split|join|merge|parallel|branch|if|whether|either|otherwise)\b", re.I
)


CROSSING_NOTE = "One crossing line is unavoidable"


NO_STAGE_REPLY = "NO_STAGE_REPLY"


LAYOUT_ASKS = (
	(
		"spacing",
		re.compile(r"\b(?:spac(?:e|ed|ing)|spread|cramped|crowded|squashed|too close|apart|gaps?)\b", re.I),
	),
	(
		"alignment",
		re.compile(r"\b(?:align\w*|misaligned|line[sd]? (?:them )?up|lined up|straighten\w*)\b", re.I),
	),
	(
		"crossings",
		re.compile(r"\b(?:cross(?:ing|es|ed)?|criss-?cross\w*|tangl\w*|untangle|overlap\w*)\b", re.I),
	),
	("convergence", re.compile(r"\b(?:converg\w*|come together|meet at)\b", re.I)),
)


