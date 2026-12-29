import { describe, expect, it } from "vitest";
import { keepsDrawing, listedReferences } from "@/utils/bpmnLayout";

const shape = (id, x) =>
	`<bpmndi:BPMNShape id="${id}_di" bpmnElement="${id}"><dc:Bounds x="${x}" y="80" width="100" height="80" /></bpmndi:BPMNShape>`;
const edge = (id, label = "") =>
	`<bpmndi:BPMNEdge id="${id}_di" bpmnElement="${id}"><di:waypoint x="136" y="118" /><di:waypoint x="190" y="118" />${label}</bpmndi:BPMNEdge>`;
const map = ({
	executable = "false",
	x = 190,
	extra = "",
	extraDrawing = "",
	refs = true,
	edges = edge("f1"),
} = {}) =>
	`<bpmn:definitions><bpmn:message id="m1" name="Approved" /><bpmn:process id="P" isExecutable="${executable}">` +
	`<bpmn:startEvent id="s">${refs ? "<bpmn:outgoing>f1</bpmn:outgoing>" : ""}</bpmn:startEvent>` +
	`<bpmn:userTask id="t">${refs ? "<bpmn:incoming>f1</bpmn:incoming>" : ""}</bpmn:userTask>` +
	`<bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="t" />${extra}</bpmn:process>` +
	`<bpmndi:BPMNPlane id="Pl" bpmnElement="P">${shape("s", 100)}${shape("t", x)}${edges}${extraDrawing}</bpmndi:BPMNPlane></bpmn:definitions>`;

describe("keepsDrawing", () => {
	it("accepts a map where only the executable flag changed", () => {
		expect(keepsDrawing(map(), map({ executable: "true" }))).toBe(true);
	});

	it("accepts a new step when the rest stays in place and everything is drawn", () => {
		const extra = '<bpmn:task id="n" />';
		expect(keepsDrawing(map(), map({ extra, extraDrawing: shape("n", 400) }))).toBe(true);
	});

	it("ignores a label that moved", () => {
		const label =
			'<bpmndi:BPMNLabel><dc:Bounds x="1" y="2" width="3" height="4" /></bpmndi:BPMNLabel>';
		expect(keepsDrawing(map(), map({ edges: edge("f1", label) }))).toBe(true);
	});

	it("refuses a map with a moved or missing shape, or an empty canvas", () => {
		expect(keepsDrawing(map(), map({ x: 500 }))).toBe(false);
		expect(keepsDrawing(map({ extraDrawing: shape("n", 400) }), map())).toBe(false);
		expect(keepsDrawing("", map())).toBe(false);
	});

	it("refuses a map with an arrow that is not drawn or not listed on its steps", () => {
		const extra = '<bpmn:sequenceFlow id="f2" sourceRef="t" targetRef="s" />';
		expect(keepsDrawing(map(), map({ extra }))).toBe(false);
		expect(keepsDrawing(map(), map({ refs: false }))).toBe(false);
	});
});

describe("listedReferences", () => {
	it("names each reference once with its direction", () => {
		expect([...listedReferences(map())]).toEqual(["outgoing:f1", "incoming:f1"]);
		expect(listedReferences(map({ refs: false })).size).toBe(0);
	});
});
