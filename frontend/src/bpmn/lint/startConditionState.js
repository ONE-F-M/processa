/** What the server found in each start condition, filled in by useStartConditionLintState. */

import { is } from "bpmnlint-utils";

import { attr } from "./aiShapes.js";

const results = new Map();

const key = (doctype, condition) => JSON.stringify([doctype, condition]);

export function storeStartConditionResults(checked, answers) {
	checked.forEach(({ doctype, condition }, index) => results.set(key(doctype, condition), answers[index]));
}

export function hasStartConditionResult(doctype, condition) {
	return results.has(key(doctype, condition));
}

/** A start event's trigger DocType and start condition, or null when it has no condition or DocType. */
export function startCondition(node) {
	if (!is(node, "bpmn:StartEvent")) {
		return null;
	}
	const definition = (node.eventDefinitions || []).find((d) => is(d, "bpmn:ConditionalEventDefinition"));
	const condition = String(definition?.condition?.body || "").trim();
	const doctype = attr(node, "triggerDoctype") || (definition && attr(definition, "triggerDoctype"));
	return condition && doctype ? { doctype, condition } : null;
}

/** The server's answer for a start event's condition, or null while it is unknown. */
export function startConditionResult(node) {
	const found = startCondition(node);
	return found ? { ...found, ...results.get(key(found.doctype, found.condition)) } : null;
}
