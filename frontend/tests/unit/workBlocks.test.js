import { test } from "vitest";
import assert from "node:assert/strict";

import {
	applyRecord,
	blockFromEntry,
	clock,
	collapseFinished,
	delegatedBlock,
	duration,
	newBlock,
	recordFromStream,
	stepCount,
} from "@/utils/workBlocks.js";

const MESSAGE = {
	agent: "logix_agent",
	step: { element_id: "Task_1", element_name: "Validate Leave" },
	brief: "Check the leave balance",
	task: "A2A-1",
};

const RECORDED = [
	{ kind: "status", state: "working" },
	{ kind: "reasoning", text: "Plan first" },
	{ kind: "tool_start", toolCallId: "c1", toolCallName: "read_form" },
	{ kind: "progress", message: "Reviewing the script" },
	{ kind: "tool_end", toolCallId: "c1", toolCallName: "read_form", summary: "found Leave Policy", elapsedMs: 1200 },
	{ kind: "tool_start", toolCallId: "c2", toolCallName: "finalize" },
	{ kind: "tool_end", toolCallId: "c2", toolCallName: "finalize", summary: "finalized", elapsedMs: 340 },
	{ kind: "status", state: "done", elapsedMs: 34000 },
];

function replay(records) {
	const block = delegatedBlock(MESSAGE, 1000);
	records.forEach((r) => applyRecord(block, r));
	return block;
}

test("a delegated block is headed with the agent and the step and keeps the brief", () => {
	const block = delegatedBlock(MESSAGE, 1000);
	assert.equal(block.title, "Logix · Validate Leave");
	assert.equal(block.brief, "Check the leave balance");
	assert.equal(block.id, "A2A-1");
	assert.equal(block.state, "working");
});

test("rows keep the order the events arrived in, with reasoning between the tool steps", () => {
	const block = replay(RECORDED);
	assert.deepEqual(
		block.rows.map((r) => (r.kind === "tool" ? r.name : r.kind)),
		["reasoning", "read_form", "finalize"],
	);
});

test("a tool step goes from running to done with its result and time", () => {
	const block = replay(RECORDED.slice(0, 3));
	assert.equal(block.rows[1].state, "running");
	applyRecord(block, RECORDED[4]);
	assert.deepEqual([block.rows[1].state, block.rows[1].summary, block.rows[1].elapsedMs], ["done", "found Leave Policy", 1200]);
});

test("a progress line is the block's note while it works and is cleared when it ends", () => {
	const block = replay(RECORDED.slice(0, 4));
	assert.equal(block.note, "Reviewing the script");
	applyRecord(block, RECORDED[7]);
	assert.equal(block.note, "");
});

test("the status moves from working to done with its time, or to failed with the reason", () => {
	const done = replay(RECORDED);
	assert.deepEqual([done.state, done.elapsedMs], ["done", 34000]);
	const failed = replay([{ kind: "status", state: "failed", reason: "model call failed" }]);
	assert.deepEqual([failed.state, failed.reason], ["failed", "model call failed"]);
});

test("a tool end that arrives without its start still makes a done row", () => {
	const block = replay([RECORDED[4]]);
	assert.deepEqual([block.rows.length, block.rows[0].state], [1, "done"]);
});

test("a finished block collapses when a newer one starts, and a running one stays open", () => {
	const finished = replay(RECORDED);
	const running = newBlock({ id: "A2A-2", agent: "docu_agent", title: "Docu · Form" });
	collapseFinished([finished, running], "A2A-2");
	assert.deepEqual([finished.collapsed, running.collapsed], [true, false]);
	collapseFinished([finished, running], "A2A-3");
	assert.equal(running.collapsed, false);
});

test("the step count is the tool steps only", () => {
	assert.equal(stepCount(replay(RECORDED)), 2);
});

test("a stream event with a tool call id becomes a record, one without it does not", () => {
	assert.deepEqual(
		recordFromStream({ type: "TOOL_CALL_END", toolCallId: "t1", toolCallName: "clarify", summary: "ok", elapsedMs: 5 }),
		{ kind: "tool_end", toolCallId: "t1", toolCallName: "clarify", summary: "ok", elapsedMs: 5 },
	);
	assert.equal(recordFromStream({ type: "TOOL_CALL_START", toolCallName: "clarify" }), null);
	assert.deepEqual(recordFromStream({ type: "CUSTOM", name: "onefm.reasoning", value: { text: "hm" } }), {
		kind: "reasoning",
		text: "hm",
	});
	assert.equal(recordFromStream({ type: "TEXT_MESSAGE_CONTENT", delta: "x" }), null);
});

test("times read as 0:29, 340 ms, 1.2 s and 34 s", () => {
	assert.equal(clock(29000), "0:29");
	assert.equal(clock(125000), "2:05");
	assert.equal(duration(340), "340 ms");
	assert.equal(duration(1200), "1.2 s");
	assert.equal(duration(34000), "34 s");
	assert.equal(duration(null), "");
});

test("ProsAlly's stored block reloads with the task it ran", () => {
	const block = blockFromEntry({
		task: "own-1",
		agent: "prosally_agent",
		state: "completed",
		timestamp: "2026-01-01 10:00:00",
		event_log: [{ kind: "tool_start", toolCallId: "c1", toolCallName: "generate_process" }],
	});
	assert.equal(block.title, "Drawing the process");
	assert.equal(block.state, "done");
});
