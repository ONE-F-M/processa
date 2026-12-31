import { describe, expect, it } from "vitest";
import { atifStep, atifTrajectory } from "../../src/utils/runAtif.js";
import { buildRunModel } from "../../src/utils/runDetail.js";
import {
	contextView,
	firstSelection,
	selectedStepNumber,
	timelineView,
	waterfallRows,
} from "../../src/utils/runDetailViews.js";
import { NOT_RECORDED } from "../../src/utils/runFormat.js";
import { selectionDetail } from "../../src/utils/runStepDetail.js";

const SHOW = { user: true, agent: true, tools: true };
const at = (seconds) => `2026-10-01 16:41:${String(seconds).padStart(2, "0")}.000000`;

function step(index, role, extra = {}) {
	return {
		name: `STEP-${index}`,
		step_index: index,
		role,
		step_kind: role === "tool" ? "tool_turn" : "prompt",
		content: "",
		latency_ms: 0,
		prompt_tokens: 0,
		completion_tokens: 0,
		cache_read_tokens: 0,
		cache_write_tokens: 0,
		cost: 0,
		tool_calls: [],
		child_runs: [],
		sub_call: null,
		...extra,
	};
}

function child(name, agent) {
	return {
		run: { name, agent_configuration: agent, status: "Success", duration_ms: 2000 },
		rollup: { runs: 1, total_tokens: 150, estimated_cost: 0.0002 },
	};
}

function makeDetail(run = {}, steps) {
	return {
		run: {
			name: "RUN-1",
			status: "Success",
			model: "claude-sonnet-4-5",
			agent_configuration: "Docu Agent",
			bpmn_label: "Run Docu Agent",
			instance: "INST-1",
			origin: "production",
			started_at: at(0),
			duration_ms: 16000,
			agent_latency_ms: 15000,
			total_prompt_tokens: 6000,
			total_completion_tokens: 300,
			total_tokens: 6300,
			total_cache_read_tokens: 3000,
			estimated_cost: 0.023,
			goal_completion: "Not Achieved",
			completion_basis: "write_schema failed",
			...run,
		},
		agent_model: "claude-sonnet-4-5",
		instance: { name: "INST-1", initiated_by: "owner@example.com" },
		conversation: null,
		parent: null,
		system_prompt: "You are Docu.".repeat(40),
		siblings: [],
		tree: {
			rollup: { runs: 2, total_tokens: 6450, estimated_cost: 0.0232 },
			unplaced_children: [],
			steps: steps || [
				step(1, "system", { content: "You are Docu.", started_at: at(0) }),
				step(2, "user", { content: "Hello\nsecond line", started_at: at(0) }),
				step(3, "tool", {
					content: "I will classify.",
					started_at: at(1),
					latency_ms: 4000,
					model_latency_ms: 3000,
					prompt_tokens: 2000,
					completion_tokens: 100,
					cache_read_tokens: 1000,
					cost: 0.01,
					tool_calls: [
						{
							tool_name: "classify_intent",
							status: "Success",
							tool_source: "diagram_task",
							tool_args: "{}",
							tool_result: "ok",
						},
					],
					child_runs: [child("RUN-CHILD", "Classifier")],
				}),
				step(4, "assistant", {
					step_kind: "sub_call",
					content: "[sub-call: classify_intent via claude-sonnet-4-5; turn 1] {}",
					started_at: at(2),
					latency_ms: 2000,
					prompt_tokens: 500,
					completion_tokens: 50,
					cost: 0.002,
					sub_call: { tool: "classify_intent", model: "claude-sonnet-4-5", turn_no: 1 },
				}),
				step(5, "tool", {
					started_at: at(6),
					latency_ms: 2000,
					prompt_tokens: 2500,
					completion_tokens: 80,
					cost: 0.006,
					error_code: "TOOL_ERROR",
					error_message: "write_schema: boom",
					tool_calls: [
						{
							tool_name: "write_schema",
							status: "Error",
							tool_args: '{"doctype":"ToDo"}',
							tool_result: "TypeError: boom",
						},
					],
				}),
				step(6, "assistant", {
					step_kind: "model_call",
					content: "Done.",
					started_at: at(9),
					latency_ms: 1000,
					prompt_tokens: 2600,
					completion_tokens: 70,
					cost: 0.005,
				}),
			],
		},
	};
}

describe("buildRunModel", () => {
	const model = buildRunModel(makeDetail());

	it("numbers every step from one and sorts them into kinds", () => {
		expect(model.steps.map((s) => `${s.n}:${s.kind}`)).toEqual([
			"1:prompt",
			"2:prompt",
			"3:model",
			"4:sub",
			"5:model",
			"6:model",
		]);
		expect(model.turns.map((t) => [t.label, t.members.length])).toEqual([
			["Turn 1: Hello", 6],
		]);
		expect(model.steps[3].text).toBe("{}");
	});

	it("fills the six cards, with the linked runs on tokens and cost", () => {
		expect(model.cards.map((c) => [c.label, c.value])).toEqual([
			["Steps", "6"],
			["Tokens", "6.3k"],
			["Cost", "$0.0230"],
			["Duration", "16.0s"],
			["Errors", "1"],
			["Peak context", "2.6k"],
		]);
		expect(model.cards[0].note).toBe("1 turn, 3 model calls, 2 tool calls, 1 sub-call");
		expect(model.cards[1].note).toBe("6k in, 300 out, 50% cached");
		expect(model.cards[1].extra).toBe("6.5k with 1 linked run");
		expect(model.cards[2].extra).toBe("$0.0232 with linked runs");
		expect(model.cards[4].note).toBe("1 failed tool call");
		expect(model.cards[5].note).toBe("Step 6");
	});

	it("lists the problems and warns when a run marked Success had failures", () => {
		expect(model.problems.map((p) => [p.level, p.title, p.target])).toEqual([
			["error", "Step 5: write_schema failed", "t5_0"],
			["warning", "Run is marked Success", "s6"],
			["warning", "Goal not achieved", "s6"],
		]);
		expect(model.banner).toEqual({
			tone: "amber",
			code: "",
			text: "Marked Success, but 1 of 2 tool calls failed and the goal was not achieved.",
		});
		expect(firstSelection(model)).toBe("t5_0");
		const failedTool = model.tools.find((t) => t.failed);
		expect([failedTool.id, failedTool.label, failedTool.theme]).toEqual([
			"t5_0",
			"Failed",
			"red",
		]);
	});

	it("puts a linked run under the tool call that started it", () => {
		expect(model.children.map((c) => [c.id, c.agent, c.via])).toEqual([
			["RUN-CHILD", "Classifier", "classify_intent, step 3"],
		]);
		expect(selectedStepNumber(model, "cRUN-CHILD")).toBe(3);
	});

	it("shows a failed run's error code and message in the banner", () => {
		const failed = buildRunModel(
			makeDetail(
				{ status: "Error", error_code: "BUDGET_EXCEEDED", error_message: "Over the cap" },
				[],
			),
		);
		expect(failed.banner).toEqual({
			tone: "red",
			code: "BUDGET_EXCEEDED",
			text: "Over the cap",
		});
		expect(failed.cards[4].value).toBe("1");
		expect(failed.cards[4].note).toBe("The run failed");
		expect(failed.cards[5].value).toBe(NOT_RECORDED);
		expect(firstSelection(failed)).toBe("");
	});

	it("says Not recorded for a cost that was never saved, never zero", () => {
		const unknown = buildRunModel(makeDetail({ estimated_cost: null }));
		expect(unknown.cards[2].value).toBe(NOT_RECORDED);
		expect(atifTrajectory(unknown).final_metrics.total_cost_usd).toBeUndefined();
		expect(atifTrajectory(model).final_metrics.total_cost_usd).toBe(0.023);
	});

	it("places the wait for a person at the longest pause when that pause explains it", () => {
		const steps = [
			step(1, "user", { content: "Go", started_at: at(0) }),
			step(2, "assistant", {
				step_kind: "model_call",
				started_at: at(50),
				latency_ms: 1000,
				prompt_tokens: 10,
			}),
		];
		const waited = buildRunModel(
			makeDetail({ human_wait_ms: 48000, duration_ms: 51000 }, steps),
		);
		expect(waited.wait).toMatchObject({ n: 2, id: "a2_0", durMs: 48000 });
		expect(waited.marks).toEqual([
			{ kind: "approval", n: 2, label: "Waiting for a person, 48.0s", target: "a2_0" },
		]);
		expect(selectionDetail(waited, "a2_0", makeDetail()).tabs).toEqual(["Task"]);
		const unplaced = buildRunModel(makeDetail({ human_wait_ms: 400000 }, steps));
		expect(unplaced.wait.n).toBe(0);
		expect(unplaced.marks).toEqual([]);
	});
});

describe("waterfallRows", () => {
	const model = buildRunModel(makeDetail());
	const kinds = (rows) => rows.map((r) => `${r.kind}:${r.label}`);

	it("lists the turn, then each step with its tool calls and linked runs under it", () => {
		expect(kinds(waterfallRows(model, { collapsed: {}, query: "", show: SHOW }))).toEqual([
			"group:Turn 1: Hello",
			"message:You are Docu.",
			"message:Hello",
			"model:claude-sonnet-4-5",
			"tool:classify_intent",
			"child:Classifier",
			"sub:Model call made by classify_intent",
			"model:claude-sonnet-4-5",
			"tool:write_schema",
			"model:claude-sonnet-4-5",
		]);
	});

	it("hides a closed turn, filters by text and by the steps shown", () => {
		expect(
			waterfallRows(model, { collapsed: { g1: true }, query: "", show: SHOW }),
		).toHaveLength(1);
		expect(
			kinds(waterfallRows(model, { collapsed: {}, query: "write_schema", show: SHOW })),
		).toEqual(["tool:write_schema"]);
		const noTools = waterfallRows(model, {
			collapsed: {},
			query: "",
			show: { ...SHOW, tools: false },
		});
		expect(noTools.some((r) => r.kind === "tool" || r.kind === "child")).toBe(false);
	});

	it("marks the failed tool call and gives a tool call a tick at the end of its step", () => {
		const failed = waterfallRows(model, { collapsed: {}, query: "", show: SHOW }).find(
			(r) => r.id === "t5_0",
		);
		expect(failed.tone).toBe("failed");
		expect(failed.sub).toBe("Failed: TypeError: boom");
		expect(failed.time).toBe("-");
	});
});

describe("timelineView and contextView", () => {
	const model = buildRunModel(makeDetail());

	it("draws the context size of each model call and marks the failed step", () => {
		const view = timelineView(model, {
			chart: "context",
			selection: "t5_0",
			show: SHOW,
			cumulative: true,
		});
		expect(view.countLabel).toBe("Step 5 of 6");
		expect(view.peakLabel).toBe("Peak 2.6k, step 6");
		expect(view.points.map((p) => p.id)).toEqual(["s3", "s5", "s6"]);
		expect(view.fails.map((f) => f.label)).toEqual(["Step 5 failed: TOOL_ERROR"]);
		expect(view.legend.map((l) => l.label)).toEqual([
			"Context size sent to the model",
			"Failed step",
			"Turn start",
		]);
		expect(view.cumulative.startsWith("M")).toBe(true);
	});

	it("switches to tokens per call, with the sub-call as its own bar", () => {
		const view = timelineView(model, {
			chart: "calls",
			selection: "",
			show: SHOW,
			cumulative: true,
		});
		expect(view.countLabel).toBe("6 steps");
		expect(view.bars.map((b) => b.tone)).toEqual(["plain", "sub", "failed", "plain"]);
		expect(view.peakLabel).toBe("Largest call 2.7k");
		expect(view.cumulative).toBe("");
	});

	it("shows how full the window was on each call and how much came from cache", () => {
		const view = contextView(model, 3, 480);
		expect(view.title).toBe("Step 3, 2k in, 100 out (50% cached)");
		expect(view.calls.map((c) => [c.n, c.tools, c.peak])).toEqual([
			[3, "classify_intent", false],
			[5, "write_schema", false],
			[6, "final reply", true],
		]);
		expect(view.cached).toBe("1,000 of 2,000 prompt tokens served from cache (50%)");
	});
});

describe("selectionDetail", () => {
	const detail = makeDetail();
	const model = buildRunModel(detail);

	it("opens a model call with Request, Response, Usage and Raw", () => {
		const view = selectionDetail(model, "s3", detail);
		expect(view.heading).toBe("3 of 6: Model call");
		expect(view.tabs).toEqual(["Request", "Response", "Usage", "Raw"]);
		expect(view.request.toolsSeen).toEqual([
			{ name: "classify_intent", called: true },
			{ name: "write_schema", called: false },
		]);
		expect(view.usage.find((f) => f.label === "Model time").value).toBe("3.0s");
		expect(view.usage.find((f) => f.label === "Tool time").value).toBe("1.0s");
		expect(view.usage.find((f) => f.label === "Thinking tokens").value).toBe(NOT_RECORDED);
		expect(view.responseFacts.find((f) => f.label === "Stop reason").value).toBe(NOT_RECORDED);
	});

	it("opens a prompt, a sub-call, a tool call and a linked run with their own tabs", () => {
		expect(selectionDetail(model, "s1", detail).tabs).toEqual(["Content", "Raw"]);
		expect(selectionDetail(model, "s4", detail).tabs).toEqual(["Response", "Usage", "Raw"]);
		const tool = selectionDetail(model, "t5_0", detail);
		expect(tool.tabs).toEqual(["Call", "Raw"]);
		expect(tool.error).toEqual({ code: "TOOL_ERROR", message: "TypeError: boom" });
		expect(
			selectionDetail(model, "cRUN-CHILD", detail).facts.find(
				(f) => f.label === "Started by",
			).value,
		).toBe("classify_intent, step 3");
	});

	it("returns nothing for an id that is not in the run", () => {
		expect(selectionDetail(model, "s9", detail)).toBeNull();
		expect(selectionDetail(model, "t3_4", detail)).toBeNull();
		expect(selectionDetail(model, "cNOPE", detail)).toBeNull();
	});

	it("shows the recorded ids and stop reason once the site saves them", () => {
		const recorded = makeDetail();
		Object.assign(recorded.tree.steps[2], {
			stop_reason: "tool_use",
			response_id: "msg_1",
			thinking: "Check intent first.",
			thinking_tokens: 12,
		});
		recorded.tree.steps[2].tool_calls[0].tool_call_id = "toolu_1";
		const view = selectionDetail(buildRunModel(recorded), "s3", recorded);
		expect(view.responseFacts.find((f) => f.label === "Stop reason").value).toBe("tool_use");
		expect(view.thinking).toBe("Check intent first.");
		expect(view.toolCards[0].callId).toBe("toolu_1");
		const record = atifStep(buildRunModel(recorded), buildRunModel(recorded).steps[2]);
		expect(record.actions[0].action_id).toBe("toolu_1");
		expect(record.response_id).toBe("msg_1");
		expect(record.metrics.cache_write_tokens).toBeUndefined();
	});
});
