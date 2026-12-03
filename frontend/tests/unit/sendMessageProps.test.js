import { beforeEach, expect, test, vi } from "vitest"

import { BpmnModdle } from "bpmn-moddle"
import traverse from "bpmnlint/lib/traverse.js"

const modeling = { updateModdleProperties: vi.fn() }
vi.mock("bpmn-js-properties-panel", () => ({
	useService: (name) => ({ modeling, translate: (text) => text })[name],
}))
vi.mock("frappe-ui", () => ({ createResource: vi.fn(), frappeRequest: vi.fn() }))
vi.mock("@/bpmn/shared/RecordPickerField", () => ({ RecordPickerField: () => null }))

import serviceTaskMissingConfig from "@/bpmn/lint/rules/service-task-missing-config.js"
import { ServiceTaskProps } from "@/bpmn/serviceTaskPropertiesProvider/ServiceTaskProps.js"

beforeEach(() => modeling.updateModdleProperties.mockClear())

/** A Service Task element whose spiffworkflow attributes are the given values. */
function elementWith(attrs) {
	const bo = { get: (name) => attrs[name.replace("spiffworkflow:", "")] }
	return { businessObject: bo }
}

/** Every vnode in a component's output, depth first, with function components expanded. */
function vnodes(node) {
	if (!node || typeof node !== "object") return []
	if (typeof node.type === "function" && !node.type.prototype?.render) return vnodes(node.type(node.props))
	const children = [node.props?.children].flat()
	return [node, ...children.flatMap(vnodes)]
}

function render(entry) {
	return entry.component({ element: entry.element, id: entry.id })
}

const patchOf = () => modeling.updateModdleProperties.mock.calls.at(-1)[2]

test("Send Message is listed after Connector", () => {
	const [typeEntry] = ServiceTaskProps({ element: elementWith({}) })
	const options = render(typeEntry).props.getOptions().map((option) => option.value)

	expect(options.slice(-2)).toEqual(["connector", "send_message"])
})

test("Send Message shows Message, Target DocType, Target Name and Data, in that order", () => {
	const entries = ServiceTaskProps({ element: elementWith({ serviceType: "send_message" }) })

	expect(entries.map((entry) => entry.id)).toEqual([
		"spiffworkflow-serviceType",
		"spiffworkflow-messageName",
		"spiffworkflow-messageTargetDoctype",
		"spiffworkflow-messageTargetName",
		"spiffworkflow-messagePayloadRows",
	])
	const targetName = vnodes(render(entries[3]))
	expect(targetName.some((node) => node.props?.children === "Jinja, for example {{ conversation }}")).toBe(true)
})

test("a field is saved when it loses focus, and an emptied field removes its attribute", () => {
	const entries = ServiceTaskProps({ element: elementWith({ serviceType: "send_message", messageName: "Old" }) })
	const input = vnodes(render(entries[1])).find((node) => node.type === "input")

	input.props.onChange({ target: { value: " ChatConversation_Message_Action " } })
	expect(patchOf()).toEqual({ "spiffworkflow:messageName": "ChatConversation_Message_Action" })

	input.props.onChange({ target: { value: "" } })
	expect(patchOf()).toEqual({ "spiffworkflow:messageName": undefined })
})

test("data rows are saved as a JSON list of key and value, and removing the last one removes the attribute", () => {
	const rows = JSON.stringify([{ key: "user_text", value: "{{ user_text }}" }])
	const entries = ServiceTaskProps({ element: elementWith({ serviceType: "send_message", messagePayloadRows: rows }) })
	const tree = vnodes(render(entries[4]))
	const [key, value] = tree.filter((node) => node.type === "input")

	value.props.onChange({ target: { value: "{{ comment }}" } })
	expect(JSON.parse(patchOf()["spiffworkflow:messagePayloadRows"])).toEqual([{ key: "user_text", value: "{{ comment }}" }])

	key.props.onChange({ target: { value: "sender" } })
	expect(JSON.parse(patchOf()["spiffworkflow:messagePayloadRows"])).toEqual([{ key: "sender", value: "{{ user_text }}" }])

	tree.find((node) => node.props?.title === "Remove row").props.onClick()
	expect(patchOf()).toEqual({ "spiffworkflow:messagePayloadRows": undefined })

	tree.find((node) => node.props?.class === "bpmn-add-row-btn").props.onClick()
	expect(JSON.parse(patchOf()["spiffworkflow:messagePayloadRows"])).toHaveLength(2)
})

test("changing the service type clears the four message attributes", () => {
	const [typeEntry] = ServiceTaskProps({ element: elementWith({ serviceType: "send_message" }) })

	render(typeEntry).props.setValue("connector")

	const patch = patchOf()
	expect(patch["spiffworkflow:serviceType"]).toBe("connector")
	for (const name of ["messageName", "messageTargetDoctype", "messageTargetName", "messagePayloadRows"]) {
		expect(patch).toHaveProperty(`spiffworkflow:${name}`, undefined)
	}
})

const task = (attrs) => `<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
    xmlns:spiffworkflow="http://spiffworkflow.org/bpmn/schema/1.0/core" id="d">
  <bpmn:process id="p" isExecutable="true">
    <bpmn:serviceTask id="send" name="Send" spiffworkflow:serviceType="send_message" ${attrs} />
  </bpmn:process>
</bpmn:definitions>`

async function lint(xml) {
	const { rootElement } = await new BpmnModdle().fromXML(xml)
	const { check } = serviceTaskMissingConfig()
	const reported = []
	traverse(rootElement, { enter: (node) => check(node, { report: (id, message) => reported.push(message) }) })
	return reported
}

test("a Send Message task without a message, a target DocType or a target name is flagged", async () => {
	const warning = "Send Message needs a message, a target DocType and a target name."
	const message = 'spiffworkflow:messageName="Hi"'
	const doctype = 'spiffworkflow:messageTargetDoctype="Note"'
	const name = 'spiffworkflow:messageTargetName="{{ conversation }}"'
	expect(await lint(task(`${doctype} ${name}`))).toEqual([warning])
	expect(await lint(task(`${message} ${name}`))).toEqual([warning])
	expect(await lint(task(`${message} ${doctype}`))).toEqual([warning])
	expect(await lint(task(`${message} ${doctype} ${name}`))).toEqual([])
})
