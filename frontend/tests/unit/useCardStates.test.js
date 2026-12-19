import { beforeEach, test, vi } from "vitest";
import assert from "node:assert/strict";
import { nextTick, ref } from "vue";

const request = vi.fn(() => Promise.resolve({}));
vi.mock("frappe-ui", () => ({ frappeRequest: (...args) => request(...args) }));

const { useCardStates } = await import("@/composables/useCardStates.js");

beforeEach(() => request.mockClear());

function transcript() {
	return ref([
		{ kind: "agent", text: "Here", message: "CM-9" },
		{ kind: "custom", name: "onefm.bpmn_preview", value: {}, doneAction: "" },
		{ kind: "custom", name: "onefm.bpmn_preview", value: {}, doneAction: "" },
	]);
}

test("acting on a card saves the action on the reply that carries it", async () => {
	const items = transcript();
	useCardStates({ items });
	items.value[2].doneAction = "apply-diagram";
	await nextTick();
	assert.equal(request.mock.calls.length, 1);
	assert.deepEqual(request.mock.calls[0][0].params, {
		message: "CM-9",
		name: "onefm.bpmn_preview",
		ordinal: 1,
		action: "apply-diagram",
	});
});

test("a card is saved once and a restored card never", async () => {
	const items = transcript();
	items.value[1].restored = true;
	useCardStates({ items });
	items.value[1].doneAction = "restored";
	items.value[2].doneAction = "dismiss";
	await nextTick();
	items.value[0].text = "changed";
	items.value[2].doneAction = "dismiss";
	await nextTick();
	assert.equal(request.mock.calls.length, 1);
});

test("a card with no saved reply before it is not sent", async () => {
	const items = ref([{ kind: "custom", name: "onefm.bpmn_preview", value: {}, doneAction: "" }]);
	useCardStates({ items });
	items.value[0].doneAction = "dismiss";
	await nextTick();
	assert.equal(request.mock.calls.length, 0);
});
