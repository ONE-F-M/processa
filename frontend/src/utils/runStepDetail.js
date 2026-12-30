import { dayjs } from "../dayjs.js";
import { fmtCurrency, fmtDuration, fmtInt } from "./formatters.js";
import { atifAction, atifStep } from "./runAtif.js";
import { firstLine, fmtK, NOT_RECORDED, plural } from "./runDetail.js";
import { contextSplit } from "./runDetailViews.js";

const share = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0);
const clock = (ms) => (ms === null ? "" : dayjs(ms).format("HH:mm:ss"));

const fact = (label, value, mono = false, tone = "") => ({ label, value, mono, tone });
const known = (value, format = String) => (value || value === 0 ? format(value) : NOT_RECORDED);

function usageFacts(model, step) {
	const upTo = model.calls.filter((s) => s.n <= step.n);
	const tokens = upTo.reduce((sum, s) => sum + s.inp + s.outp, 0);
	const cost = upTo.reduce((sum, s) => sum + s.cost, 0);
	const toolMs = step.modelMs ? Math.max(step.durMs - step.modelMs, 0) : null;
	return [
		fact("Time", step.timeKnown ? clock(step.start) : NOT_RECORDED),
		fact("Input tokens", fmtInt(step.inp)),
		fact("Output tokens", fmtInt(step.outp)),
		fact("Cache read", fmtInt(step.cacheRead)),
		fact("Cache write", fmtInt(step.cacheWrite)),
		fact("Thinking tokens", known(step.raw.thinking_tokens, fmtInt)),
		fact("Cost (estimated)", step.cost ? fmtCurrency(step.cost) : NOT_RECORDED),
		fact("Cumulative", `${fmtK(tokens)}, ${fmtCurrency(cost)}`),
		fact(
			"Cache share",
			`${share(step.cacheRead, step.inp)}% (${fmtInt(step.cacheRead)} / ${fmtInt(step.inp)})`,
		),
		fact("Model time", step.modelMs ? fmtDuration(step.modelMs) : NOT_RECORDED),
		fact("Tool time", toolMs === null ? NOT_RECORDED : fmtDuration(toolMs)),
		fact("Duration", step.timeKnown ? fmtDuration(step.durMs) : NOT_RECORDED),
	];
}

function responseFacts(model, step) {
	const { run } = model;
	if (step.kind === "sub") {
		return [
			fact(
				"Kind",
				step.compaction
					? "Compaction: the history was summarised to free room"
					: "Model call made inside a tool",
			),
			fact("Made by", step.compaction ? "Processa, between turns" : `Tool ${step.subTool}`),
			fact(
				"Model",
				(step.raw.sub_call && step.raw.sub_call.model) || run.model || NOT_RECORDED,
				true,
			),
			fact("Tokens", `${fmtInt(step.inp)} in, ${fmtInt(step.outp)} out`),
		];
	}
	const reply = step.tools.length
		? `${plural(step.tools.length, "tool call")}, ${fmtInt(step.outp)} tokens`
		: `Reply, ${fmtInt(step.outp)} tokens`;
	return [
		fact("Agent", run.agent_configuration || ""),
		fact("Model", run.model || NOT_RECORDED, true),
		fact("Effort", step.raw.effort || run.effort || NOT_RECORDED),
		fact("Request", `${fmtInt(step.inp)} tokens (${fmtInt(step.cacheRead)} cached)`),
		fact("Response", reply),
		fact("Stop reason", step.raw.stop_reason || NOT_RECORDED, true),
		fact("Response id", step.raw.response_id || NOT_RECORDED, true),
	];
}

function requestView(model, step, detail) {
	const { run } = model;
	const prior = model.models.filter((s) => s.n < step.n);
	const user = model.steps.find((s) => s.source === "User" && s.n < step.n);
	const history = user ? [{ who: "User", text: firstLine(user.text) }] : [];
	for (const earlier of prior) {
		if (earlier.text) history.push({ who: "Agent", text: firstLine(earlier.text) });
		history.push(
			...earlier.tools.map((t) => ({
				who: "Tool",
				text: `${t.name} returned ${fmtInt(t.outChars)} characters${t.failed ? ", failed" : ""}`,
			})),
		);
	}
	const system = detail.system_prompt || "";
	const called = new Set(step.tools.map((t) => t.name));
	return {
		inputTotal: `${fmtInt(step.inp)} input tokens`,
		segments: step.inp ? contextSplit(model, step, system.length) : [],
		system: {
			text: system || "Not saved for this run.",
			size: `${fmtInt(system.length)} characters`,
			version: run.prompt_hash ? run.prompt_hash.slice(0, 8) : NOT_RECORDED,
		},
		user: user ? { text: user.text, size: `${fmtInt(user.text.length)} characters` } : null,
		history,
		toolsSeen: [...new Set(model.steps.flatMap((s) => s.tools.map((t) => t.name)))].map(
			(name) => ({ name, called: called.has(name) }),
		),
		memory: run.recall_query
			? {
					query: run.recall_query,
					tokens: `${fmtInt(run.memory_injected_tokens)} memory tokens added`,
				}
			: null,
	};
}

function stepDetail(model, step, detail) {
	const kinds = {
		model: "Model call",
		sub: step.compaction ? "Compaction" : "Model call made by a tool",
		prompt: step.source === "System" ? "System prompt" : "User message",
	};
	const turn = model.turns.findIndex((t) => t.members.includes(step)) + 1;
	const isCall = step.kind !== "prompt";
	return {
		kind: step.kind,
		n: step.n,
		heading: `${step.n} of ${model.count}: ${kinds[step.kind]}`,
		who: isCall ? model.run.model || "" : step.source,
		meta: `Turn ${turn}${isCall ? `, ${step.timeKnown ? fmtDuration(step.durMs) : "time not recorded"}` : ""}`,
		tabs:
			step.kind === "model"
				? ["Request", "Response", "Usage", "Raw"]
				: step.kind === "sub"
					? ["Response", "Usage", "Raw"]
					: ["Content", "Raw"],
		text: step.text,
		thinking: step.raw.thinking || "",
		contentLabel:
			step.source === "System"
				? `System instruction (${fmtInt(step.text.length)} characters)`
				: "Message sent to the agent",
		error: step.errorCode ? { code: step.errorCode, message: step.errorMessage } : null,
		request: step.kind === "model" ? requestView(model, step, detail) : null,
		responseFacts: isCall ? responseFacts(model, step) : [],
		usage: isCall ? usageFacts(model, step) : [],
		toolCards: step.tools.map((t) => ({
			id: t.id,
			name: t.name,
			status: t.status,
			bad: t.failed,
			denied: t.denied,
			callId: t.callId,
			args: t.args || "{}  (no arguments)",
			out: `${fmtInt(t.outChars)} characters returned`,
		})),
		raw: JSON.stringify(atifStep(model, step), null, 2),
		rawLabel: `ATIF step record (step_id ${step.n})`,
	};
}

function toolDetail(model, step, tool) {
	const facts = [
		fact(
			"Status",
			tool.failed ? "Failed" : tool.status,
			false,
			tool.failed ? "red" : tool.denied ? "amber" : "green",
		),
		fact("Tool source", tool.source || NOT_RECORDED, true),
		fact("Tool call id", tool.callId || NOT_RECORDED, true),
		fact("Output", `${fmtInt(tool.outChars)} characters`),
		fact("Chosen from", "Tools offered are not recorded"),
		fact("Duration", NOT_RECORDED),
	];
	if (tool.child) facts.push(fact("Linked run", `${tool.child.id}, ${tool.child.agent}`));
	return {
		kind: "tool",
		n: step.n,
		heading: `Tool call: ${tool.name}`,
		who: `Called in step ${step.n}`,
		meta: "Time not recorded",
		tabs: ["Call", "Raw"],
		error: tool.failed ? { code: "TOOL_ERROR", message: tool.result } : null,
		args: tool.args || "{}  (no arguments)",
		result: tool.result || "(empty result)",
		artifact: tool.artifact,
		artifactFile: tool.artifactFile,
		outcome: tool.outcome,
		facts,
		child: tool.child,
		raw: JSON.stringify(atifAction(step, tool, step.tools.indexOf(tool)), null, 2),
		rawLabel: `ATIF action record (step_id ${step.n})`,
	};
}

function childDetail(child) {
	return {
		kind: "child",
		n: 0,
		heading: `Linked run: ${child.agent}`,
		who: child.id,
		meta: child.reason,
		tabs: ["Run"],
		child,
		facts: [
			fact("Run", child.id, true),
			fact("Agent", child.agent),
			fact("Reason", child.reason),
			fact("Started by", child.via || "No matching tool call"),
			fact(
				"Status",
				child.status,
				false,
				child.status === "Error" ? "red" : child.status === "Success" ? "green" : "blue",
			),
			fact(
				"Tokens",
				child.linked > 0
					? `${child.tokens} with ${plural(child.linked, "linked run")}`
					: child.tokens,
			),
			fact("Cost", child.cost),
			fact("Duration", child.durMs ? fmtDuration(child.durMs) : NOT_RECORDED),
		],
	};
}

function waitDetail(model) {
	const { wait } = model;
	return {
		kind: "wait",
		n: wait.n,
		heading: "Waiting for a person",
		who: wait.task || "Task not recorded",
		meta: `Before step ${wait.n}`,
		tabs: ["Task"],
		note: "Only the total time waiting for people is saved for a run today. It is drawn at the longest pause between steps.",
		facts: [
			fact("Task", wait.task || NOT_RECORDED),
			fact("Waited", fmtDuration(wait.durMs), false, "amber"),
			fact(
				"Waiting from",
				wait.from === null ? NOT_RECORDED : dayjs(wait.from).format("D MMM, HH:mm:ss"),
			),
			fact("Done by", NOT_RECORDED),
		],
	};
}

// What the right pane shows for a selection id, or null when the id matches nothing in this run.
export function selectionDetail(model, selection, detail) {
	if (!selection) return null;
	if (selection[0] === "c") {
		const child = model.children.find((c) => c.id === selection.slice(1));
		return child ? childDetail(child) : null;
	}
	const [n, index] = selection.slice(1).split("_").map(Number);
	const step = model.steps[n - 1];
	if (selection[0] === "a")
		return model.wait && model.wait.id === selection ? waitDetail(model) : null;
	if (!step) return null;
	if (selection[0] === "s") return stepDetail(model, step, detail);
	const tool = step.tools[index];
	return tool ? toolDetail(model, step, tool) : null;
}
