import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { test, vi } from "vitest"
import assert from "node:assert/strict"
import { BpmnModdle } from "bpmn-moddle"

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }))

import { useProcessScripts } from "@/composables/Process/useProcessScripts.js"

const FIXTURES = resolve(__dirname, "../../../processa/tests/fixtures")
const PROCESS = "Visit Fixture"
const MODEL = "Step Context Fixture"

async function editorContexts() {
	const { rootElement } = await new BpmnModdle().fromXML(readFileSync(`${FIXTURES}/step_context_map.bpmn`, "utf8"))
	const pc = { props: { process: PROCESS }, activeDiagramName: { value: MODEL } }
	useProcessScripts(pc)
	const byId = {}
	const walk = (node) => {
		if (node.id) byId[node.id] = node
		;(node.flowElements || []).forEach(walk)
	}
	rootElement.rootElements.forEach(walk)
	return (id) => pc.extractProcessContext({ businessObject: byId[id] })
}

test("the editor builds the same step context the server fixture expects", async () => {
	const expected = JSON.parse(readFileSync(`${FIXTURES}/step_context_expected.json`, "utf8"))
	const contextOf = await editorContexts()
	for (const [id, context] of Object.entries(expected)) {
		assert.deepEqual(contextOf(id), context, id)
	}
})
