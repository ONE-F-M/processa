import { test } from "vitest";
import assert from "node:assert/strict";

import { restoredItems } from "@/utils/showsTime.js";
import { applyRecord, blockFromEntry } from "@/utils/workBlocks.js";

const ENTRY = {
	role: "work",
	task: "A2A-7",
	agent: "logix_agent",
	step: { element_id: "T1", element_name: "Add up" },
	brief: "write it",
	state: "completed",
	reason: "",
	elapsed_ms: 12000,
	timestamp: "2026-12-19 10:00:00.000",
	event_log: [
		{ kind: "status", state: "working" },
		{ kind: "tool_start", toolCallId: "c1", toolCallName: "read_form" },
		{ kind: "tool_end", toolCallId: "c1", toolCallName: "read_form", summary: "found", elapsedMs: 900 },
	],
};

test("a stored step becomes a block with its saved rows", () => {
	const block = blockFromEntry(ENTRY);
	assert.equal(block.id, "A2A-7");
	assert.equal(block.title, "Logix · Add up");
	assert.equal(block.rows.length, 1);
	assert.equal(block.rows[0].summary, "found");
});

test("a finished task with no closing status record shows done with its elapsed time and collapsed", () => {
	const block = blockFromEntry(ENTRY);
	assert.equal(block.state, "done");
	assert.equal(block.elapsedMs, 12000);
	assert.equal(block.collapsed, true);
});

test("a failed task shows why", () => {
	const block = blockFromEntry({ ...ENTRY, state: "failed", reason: "ran out of time" });
	assert.equal(block.state, "failed");
	assert.equal(block.reason, "ran out of time");
});

test("a task still working stays working and open, and takes live records", () => {
	const block = blockFromEntry({ ...ENTRY, state: "working" });
	assert.equal(block.state, "working");
	assert.equal(block.collapsed, false);
	applyRecord(block, { kind: "status", state: "done", elapsedMs: 5000 });
	assert.equal(block.state, "done");
});

const REPLY = (state) => ({
	role: "assistant",
	content: "Apply this?",
	message: "CM-1",
	timestamp: "2026-12-19 10:00:00",
	events: [{ name: "onefm.bpmn_preview", value: { bpmn_xml: "<x/>" }, state }],
});

test("a restored card shows the state the user left it in", () => {
	const items = restoredItems([REPLY("apply-diagram")], true);
	const card = items.find((i) => i.kind === "custom");
	assert.equal(card.doneAction, "apply-diagram");
	assert.equal(card.message, "CM-1");
});

for (const action of ["apply-diagram", "apply-script", "apply-schema", "apply-fields", "confirm-create", "dismiss"]) {
	test(`a restored card keeps the ${action} outcome`, () => {
		const card = restoredItems([REPLY(action)], true).find((i) => i.kind === "custom");
		assert.equal(card.doneAction, action);
	});
}

test("a restored card nobody acted on is concluded as before", () => {
	const items = restoredItems([REPLY("")], true);
	assert.equal(items.find((i) => i.kind === "custom").doneAction, "restored");
});

test("restored history carries delegated work between the messages", () => {
	const user = { role: "user", content: "go", timestamp: "2026-12-19 09:59:00" };
	const items = restoredItems([user, ENTRY, REPLY("")], true);
	assert.deepEqual(items.map((i) => i.kind), ["user", "work", "agent", "custom"]);
	assert.equal(items[1].block.id, "A2A-7");
});
