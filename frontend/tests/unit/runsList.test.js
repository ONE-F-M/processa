import { describe, expect, it } from "vitest";
import { buildDayBars, niceMax, runTrouble, toRunRow } from "../../src/utils/runsList.js";

const RUN = {
	name: "nfsn3rea4o",
	bpmn_label: "Run the agent",
	agent_configuration: "Docu Agent",
	model: "claude-sonnet-4-5",
	instance: "nf59do65tr",
	user: "owner@example.com",
	started_at: "2026-10-01 16:41:19",
	status: "Success",
	goal_completion: "Not Achieved",
	steps: 8,
	tool_errors: 3,
	failed_steps: 3,
	child_runs: 0,
	total_tokens: 14800,
	tree_total_tokens: 14800,
	estimated_cost: 0.023,
	tree_estimated_cost: 0.023,
	duration_ms: 15500,
	agent_latency_ms: 17300,
};

describe("runTrouble", () => {
	it("shows the run error code before anything else", () => {
		expect(runTrouble({ error_code: "BUDGET_EXCEEDED", tool_errors: 2 })).toEqual({
			text: "BUDGET_EXCEEDED",
			isCode: true,
		});
	});

	it("counts failed tool calls, one or many", () => {
		expect(runTrouble({ tool_errors: 1 }).text).toBe("1 tool error");
		expect(runTrouble({ tool_errors: 3 }).text).toBe("3 tool errors");
	});

	it("falls back to failed steps, and to nothing on a clean run", () => {
		expect(runTrouble({ failed_steps: 1 }).text).toBe("1 failed step");
		expect(runTrouble({ tool_errors: 0, failed_steps: 0 })).toBeNull();
	});
});

describe("toRunRow", () => {
	it("formats a run the way the list shows it", () => {
		const row = toRunRow(RUN);
		expect(row.started).toBe("1 Oct, 16:41");
		expect(row.goal).toBe("Not achieved");
		expect(row.tokens).toBe("14.8k");
		expect(row.cost).toBe("$0.0230");
		expect(row.duration).toBe("15.5s");
		expect(row.agentTime).toBe("Agent time: 17.3s");
		expect(row.trouble.text).toBe("3 tool errors");
		expect(row.statusTheme).toBe("green");
		expect(row.childRuns).toBe("");
		expect(row.ownTokens).toBe("");
	});

	it("leaves cost empty when none was recorded, never zero", () => {
		expect(toRunRow({ ...RUN, estimated_cost: null, tree_estimated_cost: 0 }).cost).toBe("");
		expect(toRunRow({ ...RUN, estimated_cost: 0, tree_estimated_cost: 0 }).cost).toBe("$0.00");
		const figures = toRunRow({ ...RUN, estimated_cost: null }).figures;
		expect(figures.find((f) => f.label === "Cost")).toEqual({
			label: "Cost",
			value: "Not recorded",
			muted: true,
		});
	});

	it("shows the whole tree and keeps the run's own figures for the hover", () => {
		const row = toRunRow({
			...RUN,
			child_runs: 2,
			tree_total_tokens: 20000,
			tree_estimated_cost: 0.5,
		});
		expect(row.childRuns).toBe("+2 runs");
		expect(row.tokens).toBe("20k");
		expect(row.ownTokens).toBe("This run alone: 14,800");
		expect(row.cost).toBe("$0.5000");
		expect(row.ownCost).toBe("This run alone: $0.0230");
	});

	it("reads a goal that was never judged as Unknown", () => {
		expect(toRunRow({ ...RUN, goal_completion: null }).goal).toBe("Unknown");
	});
});

describe("niceMax", () => {
	it("rounds the tallest day up to 1, 2 or 5 times a power of ten", () => {
		expect(niceMax(0)).toBe(10);
		expect(niceMax(57)).toBe(100);
		expect(niceMax(184)).toBe(200);
		expect(niceMax(201)).toBe(500);
	});
});

describe("buildDayBars", () => {
	const DAYS = [
		{ day: "2026-09-23", success: 181, error: 3, other: 0 },
		{ day: "2026-10-05", success: 2, error: 1, other: 1 },
	];

	it("draws one bar per calendar day, empty days included", () => {
		const chart = buildDayBars(DAYS, "2026-07-08", "2026-10-05");
		expect(chart.bars).toHaveLength(90);
		expect(chart.max).toBe(200);
		expect(chart.mid).toBe(100);
		expect(chart.bars[77].heights).toEqual({ error: "1.5%", other: "0%", success: "90.5%" });
		expect(chart.range).toBe("8 Jul to 5 Oct 2026");
		expect(chart.ticks.map((t) => t.label)).toEqual([
			"8 Jul",
			"22 Jul",
			"5 Aug",
			"19 Aug",
			"2 Sep",
			"16 Sep",
			"30 Sep",
		]);
		expect(chart.bars[80].text).toBe("26 Sep: 0 runs, 0 errors");
		expect(chart.bars[89].text).toBe("5 Oct: 4 runs, 1 error, 1 running or suspended");
	});

	it("starts at the first day with runs when no start date is set", () => {
		const chart = buildDayBars(DAYS, "", "2026-10-05");
		expect(chart.bars[0].key).toBe("2026-09-23");
		expect(chart.bars).toHaveLength(13);
	});

	it("still draws today when nothing matched", () => {
		expect(buildDayBars([], "", "2026-10-05").bars).toHaveLength(1);
	});
});
