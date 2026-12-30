import { dayjs } from "../dayjs.js";
import { fmtCompact, fmtCurrency, fmtDuration, fmtInt } from "./formatters.js";

export const DAY = "YYYY-MM-DD";
const STATUS_THEMES = { Success: "green", Error: "red", Running: "blue", Suspended: "orange" };
const GOALS = { Achieved: "Achieved", "Not Achieved": "Not achieved" };

function plural(count, word) {
	return `${fmtInt(count)} ${word}${count === 1 ? "" : "s"}`;
}

export function runTrouble(run) {
	if (run.error_code) return { text: run.error_code, isCode: true };
	if (run.tool_errors) return { text: plural(run.tool_errors, "tool error"), isCode: false };
	if (run.failed_steps) return { text: plural(run.failed_steps, "failed step"), isCode: false };
	return null;
}

export function toRunRow(run) {
	const hasChildren = run.child_runs > 0;
	const cost = (run.estimated_cost ?? null) === null ? "" : fmtCurrency(run.tree_estimated_cost);
	const tokens = fmtCompact(run.tree_total_tokens).replace("K", "k");
	const duration = run.duration_ms ? fmtDuration(run.duration_ms) : "";
	return {
		name: run.name,
		title: run.bpmn_label || "",
		instance: run.instance || "",
		user: run.user || "",
		agent: run.agent_configuration || run.bpmn_label || run.bpmn_id || "",
		model: run.model || "",
		started: run.started_at ? dayjs(run.started_at).format("D MMM, HH:mm") : "",
		status: run.status,
		statusTheme: STATUS_THEMES[run.status] || "gray",
		trouble: runTrouble(run),
		goal: GOALS[run.goal_completion] || "Unknown",
		steps: fmtInt(run.steps),
		childRuns: hasChildren ? `+${plural(run.child_runs, "run")}` : "",
		tokens,
		ownTokens: hasChildren ? `This run alone: ${fmtInt(run.total_tokens)}` : "",
		cost,
		ownCost: hasChildren ? `This run alone: ${fmtCurrency(run.estimated_cost)}` : "",
		duration,
		figures: [
			{ label: "Steps", value: fmtInt(run.steps) },
			{ label: "Tokens", value: tokens },
			{ label: "Cost", value: cost || "n/a", muted: !cost },
			{ label: "Time", value: duration },
		],
		agentTime: run.agent_latency_ms ? `Agent time: ${fmtDuration(run.agent_latency_ms)}` : "",
	};
}

// The axis top: the next 1, 2 or 5 times a power of ten, never under 10.
export function niceMax(value) {
	if (value <= 10) return 10;
	const power = 10 ** Math.floor(Math.log10(value));
	return [1, 2, 5, 10].map((m) => m * power).find((top) => value <= top);
}

function tickEvery(count) {
	if (count <= 7) return 1;
	if (count <= 30) return 7;
	if (count <= 98) return 14;
	return Math.ceil(count / 7);
}

// One bar per calendar day from `from` (or the first day with runs) to `to`, empty days included.
export function buildDayBars(days, from, to) {
	const byDay = Object.fromEntries(days.map((d) => [d.day, d]));
	const start = dayjs(from || days[0]?.day || to);
	const count = Math.max(dayjs(to).diff(start, "day") + 1, 1);
	const bars = Array.from({ length: count }, (_, index) => {
		const date = start.add(index, "day");
		const { success = 0, error = 0, other = 0 } = byDay[date.format(DAY)] || {};
		const label = date.format("D MMM");
		const open = other ? `, ${fmtInt(other)} running or suspended` : "";
		return {
			key: date.format(DAY),
			label,
			success,
			error,
			other,
			text: `${label}: ${plural(success + error + other, "run")}, ${plural(error, "error")}${open}`,
		};
	});
	const max = niceMax(Math.max(...bars.map((b) => b.success + b.error + b.other)));
	const share = (value) => `${(value / max) * 100}%`;
	for (const bar of bars) {
		bar.heights = {
			error: share(bar.error),
			other: share(bar.other),
			success: share(bar.success),
		};
	}
	const step = tickEvery(count);
	return {
		bars,
		max,
		mid: max / 2,
		ticks: bars
			.map((bar, index) => ({
				key: bar.key,
				label: bar.label,
				left: `${((index + 0.5) / count) * 100}%`,
				index,
			}))
			.filter((tick) => tick.index % step === 0),
		range: `${start.format("D MMM")} to ${dayjs(to).format("D MMM YYYY")}`,
	};
}

export const ORIGINS = [
	{ label: "Production", value: "production" },
	{ label: "Eval", value: "eval" },
	{ label: "All", value: "all" },
];

export const STARTED = [
	{ label: "Last 7 days", value: "7" },
	{ label: "Last 30 days", value: "30" },
	{ label: "Last 90 days", value: "90" },
	{ label: "All time", value: "all" },
];

export const SORTS = [
	{ label: "Newest", value: "newest" },
	{ label: "Oldest", value: "oldest" },
	{ label: "Slowest", value: "slowest" },
	{ label: "Most steps", value: "steps" },
	{ label: "Most expensive", value: "cost" },
	{ label: "Most tokens", value: "tokens" },
];
