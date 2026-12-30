import { dayjs } from "../dayjs.js";
import { fmtDuration, fmtInt } from "./formatters.js";
import { firstLine, fmtK, plural } from "./runDetail.js";

const pct = (value) => `${value}%`;
const share = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0);
const clock = (ms) => (ms === null ? "" : dayjs(ms).format("HH:mm:ss"));

// The step a selection belongs to: s5, t5_0 and a5_0 are step 5, a linked run is its caller's step.
export function selectedStepNumber(model, selection) {
	if (!selection) return 0;
	if (selection[0] === "c") {
		const owner = model.steps.find((step) =>
			step.tools.some((tool) => tool.child && tool.child.id === selection.slice(1)),
		);
		return owner ? owner.n : 0;
	}
	return Number(selection.slice(1).split("_")[0]) || 0;
}

export function firstSelection(model) {
	const failed = model.steps.find((step) => step.failed);
	if (!failed) return model.steps.length ? model.steps[0].id : "";
	const tool = failed.tools.find((t) => t.failed);
	return tool ? tool.id : failed.id;
}

const xOf = (model, n) => (model.count > 1 ? 0.03 + (0.94 * (n - 1)) / (model.count - 1) : 0.5);

function kindShown(step, show) {
	return step.kind === "prompt" ? show.user : show.agent;
}

// Positions for the Run timeline, in percent of the plot; the line path uses a 1000 by 120 box.
export function timelineView(model, { chart, selection, show, cumulative }) {
	const isContext = chart === "context";
	const current = selectedStepNumber(model, selection);
	const top = isContext ? model.peak.tokens : model.maxCall;
	const yMax = Math.max(top * 1.12, 1);
	const left = (n) => pct(xOf(model, n) * 100);
	const sized = model.models.filter((s) => s.inp > 0);
	const path = sized.map(
		(s) => `${(xOf(model, s.n) * 1000).toFixed(1)},${(120 - (s.inp / yMax) * 120).toFixed(1)}`,
	);
	const line = path.length ? `M${path.join(" L")}` : "";
	const first = sized.length ? (xOf(model, sized[0].n) * 1000).toFixed(1) : "0";
	const last = sized.length ? (xOf(model, sized[sized.length - 1].n) * 1000).toFixed(1) : "0";
	return {
		isContext,
		current,
		line,
		area: line ? `${line} L${last},120 L${first},120 Z` : "",
		cumulative: isContext && cumulative ? cumulativePath(model) : "",
		cumulativeLabel: `Cumulative ${fmtK(model.cumTotal)}`,
		yTop: fmtK(Math.round(top)),
		peakTop: pct(((120 - (top / yMax) * 120) / 120) * 100),
		peakLabel: isContext
			? `Peak ${fmtK(model.peak.tokens)}, step ${model.peak.n}`
			: `Largest call ${fmtK(model.maxCall)}`,
		peakOnRight: xOf(model, model.peak.n || 1) > 0.6,
		selectedLeft: current ? left(current) : "",
		countLabel: current ? `Step ${current} of ${model.count}` : plural(model.count, "step"),
		points: isContext
			? sized
					.filter((s) => kindShown(s, show))
					.map((s) => ({
						id: s.id,
						left: left(s.n),
						top: pct(((120 - (s.inp / yMax) * 120) / 120) * 100),
						on: current === s.n,
						failed: s.failed,
						label: `Step ${s.n}, ${fmtInt(s.inp)} tokens in context`,
					}))
			: [],
		bars: isContext
			? []
			: model.calls
					.filter((s) => kindShown(s, show))
					.map((s) => ({
						id: s.id,
						left: left(s.n),
						height: pct(((s.inp + s.outp) / yMax) * 100),
						width: pct(Math.max(1.5, Math.min(4, 30 / model.count))),
						tone: s.failed
							? "failed"
							: s.kind === "sub"
								? "sub"
								: current === s.n
									? "on"
									: "plain",
						label: `Step ${s.n}, ${fmtInt(s.inp + s.outp)} tokens in the call${s.kind === "sub" ? ", sub-call" : ""}`,
					})),
		ticks: model.steps.map((s) => ({
			id: s.id,
			n: s.n,
			left: left(s.n),
			on: current === s.n,
			failed: s.failed,
		})),
		fails: model.steps
			.filter((s) => s.failed)
			.map((s) => ({
				id: s.id,
				left: left(s.n),
				label: `Step ${s.n} failed${s.errorCode ? `: ${s.errorCode}` : ""}`,
			})),
		marks: model.marks.map((m) => ({ ...m, left: left(m.n) })),
		turnMarks: model.turns.map((turn, index) => ({
			id: turn.id,
			label: `T${index + 1}`,
			left: left(turn.members[0].n),
		})),
		legend: timelineLegend(model, isContext),
	};
}

// The running total of tokens in and out, step by step, on the same 1000 by 120 box.
function cumulativePath(model) {
	let running = 0;
	const points = model.steps.map((step) => {
		running += step.kind === "prompt" ? 0 : step.inp + step.outp;
		return `${(xOf(model, step.n) * 1000).toFixed(1)},${(120 - (running / Math.max(model.cumTotal, 1)) * 112).toFixed(1)}`;
	});
	return points.length ? `M${points.join(" L")}` : "";
}

function timelineLegend(model, isContext) {
	const failed = model.steps.some((s) => s.failed);
	const legend = [
		{
			swatch: isContext ? "line" : "bar",
			label: isContext ? "Context size sent to the model" : "Tokens per call, in and out",
		},
	];
	if (!isContext && model.calls.some((s) => s.kind === "sub"))
		legend.push({ swatch: "sub", label: "Sub-call made by a tool" });
	legend.push({
		swatch: "fail",
		label: failed ? "Failed step" : "Failed step (none in this run)",
	});
	if (model.marks.some((m) => m.kind === "approval"))
		legend.push({ swatch: "approval", label: "Waiting for a person" });
	if (model.marks.some((m) => m.kind === "compaction"))
		legend.push({ swatch: "compaction", label: "Compaction" });
	legend.push({ swatch: "turn", label: "Turn start" });
	return legend;
}

function turnSpan(model, members) {
	const known = members.filter((s) => s.timeKnown);
	if (!known.length) return { left: 0, width: 100, durMs: model.totalMs };
	const from = Math.min(...known.map((s) => s.start));
	const to = Math.max(...known.map((s) => s.start + s.durMs));
	return {
		left: ((from - model.startMs) / model.totalMs) * 100,
		width: ((to - from) / model.totalMs) * 100,
		durMs: to - from,
	};
}

function stepRow(model, step) {
	const isCall = step.kind !== "prompt";
	let label = firstLine(step.text);
	if (step.kind === "model") label = model.run.model || "Model call";
	if (step.kind === "sub")
		label = step.compaction ? "Compaction" : `Model call made by ${step.subTool}`;
	let sub = "";
	if (step.kind === "model")
		sub = firstLine(step.text) || (step.tools.length ? "" : "(no text)");
	if (step.kind === "sub") sub = firstLine(step.text).slice(0, 90);
	if (step.errorCode)
		sub = `${step.errorCode}${step.errorMessage ? `: ${firstLine(step.errorMessage)}` : ""}`;
	return {
		id: step.id,
		kind: step.kind === "prompt" ? "message" : step.kind,
		num: step.n,
		source: isCall ? "" : step.source,
		label,
		mono: isCall,
		sub,
		bad: Boolean(step.errorCode),
		time: isCall ? (step.timeKnown ? fmtDuration(step.durMs) : "-") : "",
		tokens: isCall ? `${fmtK(step.inp + step.outp)} tok` : "",
		left: step.left,
		width: step.width,
		tone: step.failed
			? "failed"
			: step.kind === "model"
				? "model"
				: step.kind === "sub"
					? "sub"
					: "message",
		indent: step.kind === "sub" && !step.compaction ? 3 : 1,
		hay: `${label} ${step.text}`,
	};
}

function toolRows(step, tool) {
	const rows = [
		{
			id: tool.id,
			kind: "tool",
			label: tool.name,
			mono: true,
			sub: tool.failed
				? `Failed: ${tool.result.slice(0, 80)}`
				: tool.denied
					? "Denied"
					: tool.child
						? `Handed to ${tool.child.agent}`
						: "",
			bad: tool.failed || tool.denied,
			time: "-",
			tokens: "",
			left: Math.max(step.left + step.width - 0.5, 0),
			width: 0.5,
			tone: tool.failed ? "failed" : "tool",
			indent: 2,
			hay: `${tool.name} ${tool.result}`,
		},
	];
	if (tool.child) {
		rows.push({
			id: `c${tool.child.id}`,
			kind: "child",
			label: tool.child.agent,
			sub: `Linked run ${tool.child.id}`,
			time: fmtDuration(tool.child.durMs),
			tokens: `${tool.child.tokens} tok`,
			left: step.left,
			width: tool.child.width,
			tone: "child",
			indent: 3,
			hay: `${tool.child.agent} ${tool.child.id}`,
		});
	}
	return rows;
}

function waitRow(wait) {
	return {
		id: wait.id,
		kind: "wait",
		label: `Waiting for a person${wait.task ? `: ${wait.task}` : ""}`,
		strong: true,
		sub: "Placed at the longest pause between steps",
		time: fmtDuration(wait.durMs),
		tokens: "",
		left: wait.left,
		width: wait.width,
		tone: "wait",
		indent: 3,
		hay: `waiting for a person ${wait.task}`,
	};
}

// The Waterfall: one row per turn, step, tool call, wait and linked run, on the run's time axis.
export function waterfallRows(model, { collapsed, query, show }) {
	const q = query.trim().toLowerCase();
	const matches = (row) => !q || row.hay.toLowerCase().includes(q);
	const rows = [];
	for (const turn of model.turns) {
		const closed = Boolean(collapsed[turn.id]);
		if (!q) {
			const span = turnSpan(model, turn.members);
			rows.push({
				id: turn.id,
				kind: "group",
				label: turn.label,
				strong: true,
				closed,
				time: fmtDuration(span.durMs),
				tokens: "",
				left: span.left,
				width: span.width,
				tone: "turn",
				indent: 0,
			});
		}
		if (closed && !q) continue;
		for (const step of turn.members) {
			if (model.wait && model.wait.n === step.n)
				rows.push(...[waitRow(model.wait)].filter(matches));
			if (kindShown(step, show)) rows.push(...[stepRow(model, step)].filter(matches));
			if (show.tools)
				rows.push(...step.tools.flatMap((tool) => toolRows(step, tool)).filter(matches));
		}
	}
	return rows;
}

export function waterfallAxis(model) {
	return [0, 0.25, 0.5, 0.75, 1].map((fraction) => ({
		left: pct(fraction * 100),
		label: fmtDuration(fraction * model.totalMs),
	}));
}

export function waterfallLegend(model) {
	const tools = model.steps.flatMap((s) => s.tools);
	const legend = [
		{ tone: "model", label: "Model call" },
		{ tone: "tool", label: "Tool call (a tick, its time is not recorded)" },
		{ tone: "failed", label: "Failed" },
	];
	if (model.calls.some((s) => s.kind === "sub"))
		legend.push({ tone: "sub", label: "Model call made by a tool" });
	if (model.wait && model.wait.n) legend.push({ tone: "wait", label: "Waiting for a person" });
	if (tools.some((t) => t.child)) legend.push({ tone: "child", label: "Linked run" });
	legend.push({ tone: "turn", label: "Turn" });
	return legend;
}

// How a model call's input splits; only the system prompt and earlier tool output can be told apart today.
export function contextSplit(model, step, systemLength) {
	const earlier = model.models.filter((s) => s.n < step.n).flatMap((s) => s.tools);
	const system = Math.min(Math.round(systemLength / 4), step.inp);
	const toolOutput = Math.min(
		Math.round(earlier.reduce((sum, t) => sum + t.outChars, 0) / 4),
		step.inp - system,
	);
	const rest = Math.max(0, step.inp - system - toolOutput);
	const segment = (label, short, desc, tokens, tone) => ({
		label,
		short,
		desc,
		tone,
		tokens: fmtK(tokens),
		share: pct(share(tokens, step.inp)),
		width: pct(step.inp ? (tokens / step.inp) * 100 : 0),
	});
	return [
		segment("System", "System", "System instruction and role framing", system, "system"),
		segment(
			"Tool schemas and history",
			"Tools and history",
			"Tool definitions plus earlier messages",
			rest,
			"rest",
		),
		segment(
			"Tool output",
			"Tool output",
			"Results of earlier tool calls in the window",
			toolOutput,
			"output",
		),
	];
}

export function contextView(model, focus, systemLength) {
	const sized = model.models.filter((s) => s.inp > 0);
	const current =
		sized.find((s) => s.n === focus) || sized.find((s) => s.n === model.peak.n) || sized[0];
	if (!current) return null;
	const cached = share(current.cacheRead, current.inp);
	return {
		n: current.n,
		heading: `Model calls ${sized.length}`,
		note: `(${model.cachedShare ? `${model.cachedShare}% of input tokens cached` : "none of the input tokens cached"})`,
		title: `Step ${current.n}, ${fmtK(current.inp)} in, ${fmtInt(current.outp)} out (${cached}% cached)`,
		segments: contextSplit(model, current, systemLength),
		cached: current.cacheRead
			? `${fmtInt(current.cacheRead)} of ${fmtInt(current.inp)} prompt tokens served from cache (${cached}%)`
			: `None of the ${fmtInt(current.inp)} prompt tokens came from cache`,
		previous: (sized[sized.indexOf(current) - 1] || current).n,
		next: (sized[sized.indexOf(current) + 1] || current).n,
		calls: sized.map((s) => ({
			n: s.n,
			tools: s.tools.map((t) => t.name).join(", ") || "final reply",
			toTool: s.tools.length > 0,
			peak: s.n === model.peak.n,
			fill: pct((s.inp / model.peak.tokens) * 100),
			inContext: fmtK(s.inp),
			cached: `${share(s.cacheRead, s.inp)}%`,
			active: s.n === current.n,
		})),
	};
}

export function transcriptView(model) {
	return model.steps.map((step) => {
		const base = { id: step.id, meta: step.timeKnown ? clock(step.start) : "", tools: [] };
		if (step.kind === "prompt") {
			const long = step.source === "System" && step.text.length > 280;
			return {
				...base,
				who: step.source,
				tone: "prompt",
				text: long ? `${step.text.slice(0, 280)}...` : step.text,
			};
		}
		if (step.kind === "sub") {
			const who = step.compaction
				? `Compaction, step ${step.n}`
				: `Model call made by ${step.subTool}, step ${step.n}`;
			return { ...base, who, tone: "sub", text: step.text.slice(0, 280) };
		}
		return {
			...base,
			who: `Agent, step ${step.n}`,
			tone: "agent",
			text: step.text || "(no text)",
			tools: step.tools.map((t) => ({
				id: t.id,
				name: t.name,
				out: `${fmtInt(t.outChars)} characters back`,
				status: t.status,
				bad: t.failed || t.denied,
			})),
		};
	});
}
