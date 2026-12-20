import { beforeEach, expect, test, vi } from "vitest";
import assert from "node:assert/strict";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }));

const { frappeRequest } = await import("frappe-ui");
const { formOutcome, scriptNameFor, useProsAllyCards } = await import("@/composables/ProsAlly/useProsAllyCards");
const { cardItems } = await import("@/utils/delegatedCards");
const { reviewDoneText } = await import("@/utils/reviewCards");
const { restoredItems } = await import("@/utils/showsTime");

const SCRIPT = { mode: "CREATE", modified_script: "x = 1", suggested_name: "Check Request", step_id: "Task_1" };

function cards(linkScript = vi.fn(() => true)) {
	return { linkScript, ...useProsAllyCards({ process: () => "P", getCanvasXml: async () => "", linkScript }) };
}

beforeEach(() => {
	frappeRequest.mockReset();
	globalThis.DOMParser = class {
		parseFromString(text) {
			return { body: { textContent: text } };
		}
	};
});

test("a new script is saved and linked to the step of its card", async () => {
	frappeRequest.mockResolvedValue({ name: "Check Request" });
	const { host, linkScript } = cards();
	await host.applyScript(SCRIPT);
	const call = frappeRequest.mock.calls[0][0];
	assert.match(call.url, /create_server_script$/);
	assert.deepEqual(call.params, { script_name: "Check Request", script_type: "API", script: "x = 1" });
	expect(linkScript).toHaveBeenCalledWith("Task_1", "Check Request");
});

test("a changed script updates the one it modifies", async () => {
	frappeRequest.mockResolvedValue({ name: "Old" });
	const { host, linkScript } = cards();
	await host.applyScript({ ...SCRIPT, mode: "MODIFY", apply_target: "Old" });
	assert.match(frappeRequest.mock.calls[0][0].url, /update_server_script$/);
	expect(linkScript).toHaveBeenCalledWith("Task_1", "Old");
});

test("two script cards for two steps each link their own step", async () => {
	frappeRequest.mockImplementation(async ({ params }) => ({ name: params.script_name }));
	const { host, linkScript } = cards();
	await host.applyScript({ ...SCRIPT, suggested_name: "One", step_id: "Task_1" });
	await host.applyScript({ ...SCRIPT, suggested_name: "Two", step_id: "Task_2" });
	expect(linkScript.mock.calls).toEqual([["Task_1", "One"], ["Task_2", "Two"]]);
});

test("a script that names no step is not applied", async () => {
	const { host } = cards();
	await expect(host.applyScript({ ...SCRIPT, step_id: "" })).rejects.toThrow(/which step/);
	expect(frappeRequest).not.toHaveBeenCalled();
});

test("a step that is no longer on the diagram fails the apply", async () => {
	frappeRequest.mockResolvedValue({ name: "Check Request" });
	const { host } = cards(vi.fn(() => false));
	await expect(host.applyScript(SCRIPT)).rejects.toThrow(/not on the diagram/);
});

test("a script card falls back to a name for the step", () => {
	assert.equal(scriptNameFor({ step_id: "Task_9" }), "Task_9");
});

test("a form is applied with the app and module its card shows", async () => {
	frappeRequest.mockResolvedValue({ status: "applied" });
	await cards().host.applyForm({ doctype_name: "Leave", fields: [] }, { app: "one_fm", module: "HR" });
	const params = frappeRequest.mock.calls[0][0].params;
	assert.deepEqual(JSON.parse(params.ir), { doctype_name: "Leave", fields: [], app: "one_fm", module: "HR" });
});

test("the four apply_doctype outcomes", () => {
	assert.deepEqual(formOutcome({ status: "applied" }), { action: "apply-schema" });
	assert.deepEqual(formOutcome({ status: "pending_approval" }), { action: "change-requested" });
	assert.deepEqual(formOutcome({ status: "needs_placement", message: "Pick one" }), { notice: "Pick one", placement: true });
	assert.match(formOutcome({ status: "needs_listing_decision" }).notice, /where this form should be listed/);
	assert.match(formOutcome({}).notice, /not applied/);
});

test("a correction goes to the step's agent and shows in the chat labelled with the card", async () => {
	frappeRequest.mockResolvedValue({ task: "A2A-2" });
	const push = vi.fn();
	const confirm = vi.fn();
	await cards().onCardAction({
		name: "onefm.script_diff",
		action: "correct",
		payload: { text: "use the manager", label: "Script change - Check Request" },
		item: { task: "A2A-1", ordinal: 0 },
		confirm,
		fail: vi.fn(),
		push,
	});
	assert.deepEqual(frappeRequest.mock.calls[0][0].params, {
		task: "A2A-1",
		name: "onefm.script_diff",
		ordinal: 0,
		text: "use the manager",
		label: "Script change - Check Request",
	});
	assert.equal(push.mock.calls[0][0].text, "Script change - Check Request: use the manager");
	expect(confirm).toHaveBeenCalled();
});

test("a failed correction puts the card back", async () => {
	frappeRequest.mockRejectedValue(new Error("nope"));
	const fail = vi.fn();
	await cards().onCardAction({
		name: "onefm.script_diff",
		action: "correct",
		payload: { text: "x", label: "L" },
		item: { task: "A2A-1", ordinal: 0 },
		confirm: vi.fn(),
		fail,
		push: vi.fn(),
	});
	expect(fail).toHaveBeenCalledWith("nope");
});

test("a finished apply only confirms; a reject changes nothing", async () => {
	const confirm = vi.fn();
	await cards().onCardAction({ name: "n", action: "apply-script", confirm });
	expect(confirm).toHaveBeenCalledTimes(1);
	await cards().onCardAction({ name: "n", action: "reject", confirm });
	expect(confirm).toHaveBeenCalledTimes(1);
	expect(frappeRequest).not.toHaveBeenCalled();
});

test("cards of a finished step know their task, their place and the state they were left in", () => {
	const proposals = [
		{ name: "a", value: {}, state: "" },
		{ name: "b", value: {}, state: "reject" },
		{ name: "a", value: {}, state: "apply-script" },
	];
	const items = cardItems({ task: "A2A-1", proposals, ts: "t" });
	assert.deepEqual(
		items.map((i) => [i.ordinal, i.doneAction, i.restored]),
		[[0, "", false], [0, "reject", true], [1, "apply-script", true]],
	);
	assert.ok(items.every((i) => i.task === "A2A-1" && i.kind === "custom"));
});

test("a reopened chat shows the cards right after their work block", () => {
	const work = {
		role: "work",
		task: "A2A-1",
		agent: "logix_agent",
		step: {},
		state: "completed",
		event_log: [],
		timestamp: "2026-12-20 10:00:00",
		proposals: [{ name: "onefm.script_diff", value: SCRIPT, state: "reject" }],
	};
	const items = restoredItems([work], true);
	assert.deepEqual(items.map((i) => i.kind), ["work", "custom"]);
	assert.equal(items[1].doneAction, "reject");
});

test("each outcome of a card has its own words", () => {
	assert.equal(reviewDoneText("apply-script"), "Applied");
	assert.equal(reviewDoneText("reject"), "Rejected");
	assert.equal(reviewDoneText("correct"), "Replaced");
	assert.equal(reviewDoneText("change-requested"), "Change request sent to the owner");
	assert.equal(reviewDoneText("change-requested").includes("Applied"), false);
});
