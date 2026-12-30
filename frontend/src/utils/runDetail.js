import { dayjs } from "../dayjs.js";
import { fmtCompact, fmtCurrency, fmtDuration, fmtInt } from "./formatters.js";

export const NOT_RECORDED = "Not recorded";
const SUB_CALL_TAG = /^\[sub-call:[^\]]*\]\s*/;
const GOALS = { Achieved: "Achieved", "Not Achieved": "Not achieved" };

export const fmtK = (value) => fmtCompact(value).replace("K", "k");
export const plural = (count, word) => `${fmtInt(count)} ${word}${count === 1 ? "" : "s"}`;
export const firstLine = (text) => (text || "").split("\n")[0];
const toMs = (value) => (value ? dayjs(value).valueOf() : null);
export const share = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0);
export const clock = (ms) => (ms === null ? "" : dayjs(ms).format("HH:mm:ss"));
export const STATUS_THEMES = {
	Success: "green",
	Error: "red",
	Running: "blue",
	Suspended: "orange",
};
export const SEGMENT_TONES = {
	system: "bg-blue-300",
	rest: "bg-violet-300",
	output: "bg-amber-400",
};
const sentence = (...parts) => parts.filter(Boolean).join(". ");

function prettyArgs(value) {
	if (!value || value === "{}") return "";
	try {
		return JSON.stringify(typeof value === "string" ? JSON.parse(value) : value, null, 2);
	} catch {
		return String(value);
	}
}

function toChild(node, tool) {
	const { run, rollup } = node;
	return {
		id: run.name,
		agent: run.agent_configuration || run.bpmn_label || run.bpmn_id || run.name,
		status: run.status,
		linked: rollup.runs - 1,
		tokens: fmtInt(rollup.total_tokens),
		cost: fmtCurrency(rollup.estimated_cost),
		durMs: run.duration_ms || 0,
		reason: "Sub-agent",
		via: tool ? `${tool.name}, step ${tool.n}` : "",
	};
}

function toTool(call, n, index) {
	const status = call.status || "Success";
	const result = call.tool_result || "";
	return {
		id: `t${n}_${index}`,
		n,
		name: call.tool_name || "tool",
		status,
		failed: status === "Error",
		denied: status === "Denied",
		source: call.tool_source || "",
		args: prettyArgs(call.tool_args),
		result,
		outChars: result.length,
		artifact: call.tool_artifact || "",
		artifactFile: call.artifact_file || "",
		outcome: call.outcome || "",
		callId: call.tool_call_id || "",
		child: null,
	};
}

function stepKind(raw) {
	if (raw.sub_call) return "sub";
	return raw.role === "system" || raw.role === "user" ? "prompt" : "model";
}

function toStep(raw, n) {
	const kind = stepKind(raw);
	const tools = raw.tool_calls.map((call, index) => toTool(call, n, index));
	raw.child_runs.forEach((node, index) => {
		const tool =
			tools.length === raw.child_runs.length ? tools[index] : tools.find((t) => !t.child);
		if (tool) tool.child = toChild(node, tool);
	});
	const start = toMs(raw.started_at);
	const durMs = raw.latency_ms || 0;
	return {
		n,
		id: `s${n}`,
		kind,
		source: raw.role === "system" ? "System" : raw.role === "user" ? "User" : "Agent",
		text: kind === "sub" ? (raw.content || "").replace(SUB_CALL_TAG, "") : raw.content || "",
		subTool: raw.sub_call ? raw.sub_call.tool : "",
		compaction: Boolean(raw.sub_call && raw.sub_call.tool === "compaction"),
		start,
		durMs,
		timeKnown: start !== null && (kind === "prompt" || durMs > 0),
		modelMs: raw.model_latency_ms || 0,
		inp: raw.prompt_tokens || 0,
		outp: raw.completion_tokens || 0,
		cacheRead: raw.cache_read_tokens || 0,
		cacheWrite: raw.cache_write_tokens || 0,
		cost: raw.cost || 0,
		failed: Boolean(raw.error_code) || tools.some((t) => t.failed),
		errorCode: raw.error_code || "",
		errorMessage: raw.error_message || "",
		tools,
		raw,
	};
}

// A new turn starts at each user message after the first; the system prompt stays in the first turn.
function toTurns(steps) {
	const turns = [];
	for (const step of steps) {
		const current = turns[turns.length - 1];
		const opens =
			step.source === "User" && current && current.members.some((m) => m.source === "User");
		if (!current || opens) turns.push({ id: `g${turns.length + 1}`, members: [] });
		turns[turns.length - 1].members.push(step);
	}
	return turns.map((turn, index) => {
		const user = turn.members.find((m) => m.source === "User");
		return {
			...turn,
			label: `Turn ${index + 1}${user ? `: ${firstLine(user.text).slice(0, 80)}` : ""}`,
		};
	});
}

// Only the total wait is saved, so its place is the longest pause between steps when that pause explains it.
function findWait(run, steps, startMs) {
	const waited = run.human_wait_ms || 0;
	if (!waited) return null;
	let previousEnd = startMs;
	let best = null;
	for (const step of steps) {
		if (step.start === null) continue;
		const gap = step.start - previousEnd;
		if (!best || gap > best.gap) best = { gap, n: step.n, from: previousEnd };
		previousEnd = Math.max(previousEnd, step.start + step.durMs);
	}
	const placed = best && best.gap >= waited / 2;
	return {
		durMs: waited,
		task: run.pending_human_task || "",
		n: placed ? best.n : 0,
		from: placed ? best.from : null,
		id: placed ? `a${best.n}_0` : "",
	};
}

function toProblems(run, steps, toolErrors, toolCalls) {
	const problems = [];
	const add = (level, title, detail, target) => problems.push({ level, title, detail, target });
	for (const step of steps) {
		for (const tool of step.tools) {
			if (tool.failed)
				add(
					"error",
					`Step ${step.n}: ${tool.name} failed`,
					`TOOL_ERROR. ${tool.result.slice(0, 240)}`,
					tool.id,
				);
			if (tool.denied)
				add(
					"warning",
					`Step ${step.n}: ${tool.name} was denied`,
					tool.result.slice(0, 240),
					tool.id,
				);
		}
		if (step.errorCode && !step.tools.some((t) => t.failed || t.denied)) {
			add(
				"error",
				`Step ${step.n} failed`,
				sentence(step.errorCode, step.errorMessage),
				step.id,
			);
		}
	}
	const last = steps.length ? steps[steps.length - 1].id : "";
	if (run.status === "Error")
		add("error", "Run failed", sentence(run.error_code, run.error_message), last);
	if (run.status === "Success" && toolErrors) {
		add(
			"warning",
			"Run is marked Success",
			`${toolErrors} of its ${plural(toolCalls, "tool call")} failed.`,
			last,
		);
	}
	if (run.status === "Success" && run.goal_completion === "Not Achieved") {
		add("warning", "Goal not achieved", run.completion_basis || "", last);
	}
	if (run.no_terminal_tool) add("warning", "Run ended without its final tool", "", last);
	return problems;
}

function toBanner(run, toolErrors, toolCalls) {
	if (run.status === "Error") {
		return {
			tone: "red",
			code: run.error_code || "",
			text: run.error_message || "The run ended with an error.",
		};
	}
	const notAchieved = run.goal_completion === "Not Achieved";
	if (run.status !== "Success" || (!toolErrors && !notAchieved)) return null;
	const parts = [];
	if (toolErrors) parts.push(`${toolErrors} of ${plural(toolCalls, "tool call")} failed`);
	if (notAchieved) parts.push("the goal was not achieved");
	return { tone: "amber", code: "", text: `Marked Success, but ${parts.join(" and ")}.` };
}

function toCards(run, counts, rollup, peak) {
	const linked = rollup.runs > 1 ? rollup.runs - 1 : 0;
	const tokens = run.total_tokens || counts.stepTokens;
	const costKnown = (run.estimated_cost ?? null) !== null;
	const cached = share(run.total_cache_read_tokens || 0, run.total_prompt_tokens || 0);
	const stepNote = [
		plural(counts.turns, "turn"),
		plural(counts.models, "model call"),
		plural(counts.toolCalls, "tool call"),
	];
	if (counts.subs) stepNote.push(plural(counts.subs, "sub-call"));
	const durationNote = [`Agent time ${fmtDuration(run.agent_latency_ms)}`];
	if (run.human_wait_ms)
		durationNote.push(`waiting for people ${fmtDuration(run.human_wait_ms)}`);
	const errors = counts.errors;
	let errorNote = "No failed steps";
	if (counts.toolErrors) errorNote = plural(counts.toolErrors, "failed tool call");
	else if (counts.failedSteps) errorNote = plural(counts.failedSteps, "failed step");
	else if (errors) errorNote = "The run failed";
	else if (counts.warnings) errorNote = plural(counts.warnings, "warning");
	return [
		{ label: "Steps", value: fmtInt(counts.steps), note: stepNote.join(", ") },
		{
			label: "Tokens",
			value: fmtK(tokens),
			note: `${fmtK(run.total_prompt_tokens)} in, ${fmtK(run.total_completion_tokens)} out, ${cached}% cached`,
			extra: linked
				? `${fmtK(rollup.total_tokens)} with ${plural(linked, "linked run")}`
				: "",
		},
		{
			label: "Cost",
			value: costKnown ? fmtCurrency(run.estimated_cost) : NOT_RECORDED,
			note: costKnown ? "Estimated" : "",
			extra: linked ? `${fmtCurrency(rollup.estimated_cost)} with linked runs` : "",
		},
		{
			label: "Duration",
			value: run.duration_ms ? fmtDuration(run.duration_ms) : NOT_RECORDED,
			note: durationNote.join(", "),
		},
		{ label: "Errors", value: fmtInt(errors), note: errorNote, bad: errors > 0 },
		{
			label: "Peak context",
			value: peak.n ? fmtK(peak.tokens) : NOT_RECORDED,
			note: peak.n ? `Step ${peak.n}` : "",
		},
	];
}

function toFacts(detail, counts, wait, lastModel) {
	const { run, parent, instance } = detail;
	const fact = (label, value, mono = false) => ({ label, value, mono });
	const facts = [
		fact("Status", run.status),
		fact("Agent", run.agent_configuration || run.bpmn_label || ""),
		fact("Model", run.model || detail.agent_model || NOT_RECORDED, true),
		fact("Effort", run.effort || NOT_RECORDED),
		fact(
			"Model calls",
			counts.subs
				? `${counts.models} and ${plural(counts.subs, "sub-call")}`
				: fmtInt(counts.models),
		),
	];
	if (counts.compactions) facts.push(fact("Compactions", fmtInt(counts.compactions)));
	facts.push(
		fact(
			"Tool calls",
			counts.toolErrors
				? `${counts.toolCalls}, ${counts.toolErrors} failed`
				: fmtInt(counts.toolCalls),
		),
	);
	facts.push(
		fact(
			"Started",
			run.started_at ? dayjs(run.started_at).format("D MMM, HH:mm") : NOT_RECORDED,
		),
	);
	facts.push(fact("Started by user", (instance && instance.initiated_by) || NOT_RECORDED));
	facts.push(
		fact("Queue wait", run.queue_wait_ms ? fmtDuration(run.queue_wait_ms) : NOT_RECORDED),
	);
	if (wait)
		facts.push(
			fact(
				"Waiting for a person",
				`${fmtDuration(wait.durMs)}${wait.n ? `, before step ${wait.n}` : ""}`,
			),
		);
	if (parent)
		facts.push(
			fact("Started by", parent.agent_configuration || parent.bpmn_label || parent.name),
		);
	facts.push(fact("Goal", GOALS[run.goal_completion] || "Unknown"));
	facts.push(
		fact("Stop reason", (lastModel && lastModel.raw.stop_reason) || NOT_RECORDED, true),
	);
	facts.push(fact("Cost source", "Estimated from price list"));
	return facts;
}

function toToolSummary(steps) {
	const byName = new Map();
	for (const tool of steps.flatMap((step) => step.tools)) {
		const row = byName.get(tool.name) || {
			name: tool.name,
			calls: 0,
			failed: 0,
			first: tool.id,
		};
		row.calls += 1;
		row.failed += tool.failed ? 1 : 0;
		byName.set(tool.name, row);
	}
	return [...byName.values()].map((row) => ({
		name: row.name,
		first: row.first,
		bad: row.failed > 0,
		count: row.failed
			? `${plural(row.calls, "call")}, ${row.failed} failed`
			: plural(row.calls, "call"),
	}));
}

function placeOnAxis(steps, wait, startMs, totalMs) {
	const at = (ms) => ((ms - startMs) / totalMs) * 100;
	for (const step of steps) {
		step.left = step.timeKnown ? at(step.start) : 0;
		step.width = step.timeKnown ? (step.durMs / totalMs) * 100 : 0;
		for (const tool of step.tools) {
			if (tool.child) tool.child.width = (tool.child.durMs / totalMs) * 100;
		}
	}
	if (wait && wait.n) {
		wait.left = at(wait.from);
		wait.width = (wait.durMs / totalMs) * 100;
	}
}

// Everything the Run page draws, worked out once from the get_run_detail answer.
export function buildRunModel(detail) {
	const { run, tree } = detail;
	const steps = tree.steps.map((raw, index) => toStep(raw, index + 1));
	const models = steps.filter((s) => s.kind === "model");
	const calls = steps.filter((s) => s.kind !== "prompt");
	const tools = steps.flatMap((s) => s.tools);
	const starts = steps.filter((s) => s.start !== null);
	const startMs = toMs(run.started_at) ?? (starts.length ? starts[0].start : 0);
	const lastEnd = Math.max(startMs, ...starts.map((s) => s.start + s.durMs));
	const totalMs = Math.max(run.duration_ms || 0, lastEnd - startMs, 1);
	const wait = findWait(run, steps, startMs);
	placeOnAxis(steps, wait, startMs, totalMs);
	const turns = toTurns(steps);
	const toolErrors = tools.filter((t) => t.failed).length;
	const problems = toProblems(run, steps, toolErrors, tools.length);
	const peakStep = models.reduce((best, s) => (s.inp > (best ? best.inp : 0) ? s : best), null);
	const peak = { tokens: peakStep ? peakStep.inp : 0, n: peakStep ? peakStep.n : 0 };
	const counts = {
		steps: steps.length,
		turns: turns.length,
		models: models.length,
		subs: calls.filter((s) => s.kind === "sub" && !s.compaction).length,
		compactions: calls.filter((s) => s.compaction).length,
		toolCalls: tools.length,
		toolErrors,
		failedSteps: steps.filter((s) => s.errorCode && !s.tools.some((t) => t.failed || t.denied))
			.length,
		warnings: problems.filter((p) => p.level !== "error").length,
		errors: problems.filter((p) => p.level === "error").length,
		stepTokens: calls.reduce((sum, s) => sum + s.inp + s.outp, 0),
	};
	const placed = tools.filter((t) => t.child).map((t) => t.child);
	const unplaced = tree.unplaced_children.map((node) => toChild(node, null));
	const marks = calls
		.filter((s) => s.compaction)
		.map((s) => ({
			kind: "compaction",
			n: s.n,
			label: `Compaction, step ${s.n}`,
			target: s.id,
		}));
	if (wait && wait.n)
		marks.push({
			kind: "approval",
			n: wait.n,
			label: `Waiting for a person, ${fmtDuration(wait.durMs)}`,
			target: wait.id,
		});
	return {
		run,
		steps,
		turns,
		models,
		calls,
		count: steps.length,
		totalMs,
		startMs,
		wait,
		marks,
		problems,
		counts,
		peak,
		maxCall: Math.max(0, ...calls.map((s) => s.inp + s.outp)),
		cumTotal: counts.stepTokens,
		banner: toBanner(run, toolErrors, tools.length),
		cards: toCards(run, counts, tree.rollup, peak),
		facts: toFacts(detail, counts, wait, models[models.length - 1]),
		toolSummary: toToolSummary(steps),
		children: [...placed, ...unplaced],
		goal: {
			label: GOALS[run.goal_completion] || "Unknown",
			basis: run.completion_basis || "",
			answer: run.final_output || "",
			noFinalTool: Boolean(run.no_terminal_tool),
		},
		timesMissing: calls.some((s) => !s.timeKnown),
		cachedShare: share(run.total_cache_read_tokens || 0, run.total_prompt_tokens || 0),
	};
}
