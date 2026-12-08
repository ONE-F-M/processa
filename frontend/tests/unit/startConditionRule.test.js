import { test } from "vitest"
import assert from "node:assert/strict"

import { BpmnModdle } from "bpmn-moddle"
import traverse from "bpmnlint/lib/traverse.js"

import bpmnlintrc from "@/bpmn/lint/bpmnlintrc.js"
import startConditionInvalid from "@/bpmn/lint/rules/start-condition-invalid.js"
import { storeStartConditionResults } from "@/bpmn/lint/startConditionState.js"

storeStartConditionResults(
	[
		{ doctype: "Comment", condition: 'comment_typ == "Comment"' },
		{ doctype: "Comment", condition: 'comment_type == "Comment" and' },
		{ doctype: "Comment", condition: 'comment_type == "Comment"' },
	],
	[
		{ error: null, unknown_names: ["comment_typ"] },
		{ error: "invalid syntax", unknown_names: [] },
		{ error: null, unknown_names: [] },
	]
)

const diagram = (condition, doctypeOn = "definition") => `<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="d">
  <bpmn:process id="p" isExecutable="true">
    <bpmn:startEvent id="start" ${doctypeOn === "event" ? 'spiffworkflow:triggerDoctype="Comment"' : ""}>
      <bpmn:conditionalEventDefinition ${doctypeOn === "definition" ? 'spiffworkflow:triggerDoctype="Comment"' : ""}>
        <bpmn:condition>${condition.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</bpmn:condition>
      </bpmn:conditionalEventDefinition>
    </bpmn:startEvent>
  </bpmn:process>
</bpmn:definitions>`

async function messages(xml) {
	const { rootElement } = await new BpmnModdle().fromXML(xml)
	const { check } = startConditionInvalid()
	const reported = []
	traverse(rootElement, { enter: (node) => check(node, { report: (id, message) => reported.push(message) }) })
	return reported
}

test("a name that is not a field of the trigger DocType is reported", async () => {
	assert.deepEqual(await messages(diagram('comment_typ == "Comment"')), [
		"Start condition uses comment_typ, which is not a field of Comment.",
	])
	assert.equal((await messages(diagram('comment_typ == "Comment"', "event"))).length, 1)
})

test("a condition that does not parse is reported with the parser's error", async () => {
	assert.deepEqual(await messages(diagram('comment_type == "Comment" and')), [
		"Start condition is not a valid expression: invalid syntax.",
	])
})

test("a condition with no problems, or one the server has not answered for, stays quiet", async () => {
	assert.deepEqual(await messages(diagram('comment_type == "Comment"')), [])
	assert.deepEqual(await messages(diagram("docstatus == 0")), [])
})

test("the rule only warns, so it never blocks a deploy", () => {
	assert.equal(bpmnlintrc.config.rules["custom/start-condition-invalid"], "warn")
})
