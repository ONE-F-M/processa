// Copyright (c) 2026, one-fm and contributors
// Work blocks: the live record of one piece of agent work in the ProsAlly chat.

const AGENT_NAMES = { prosally_agent: "ProsAlly", logix_agent: "Logix", docu_agent: "Docu" };

const __ = (s) => (typeof window !== "undefined" && typeof window.__ === "function" ? window.__(s) : s);

export const OWN_AGENT = "prosally_agent";

// What ProsAlly's own block is doing, read from the tool it runs.
const OWN_TASKS = {
	generate_process: "Drawing the process",
	modify_process: "Changing the process",
	read_process_map: "Reading a process map",
	get_process_links: "Reading the process links",
	search_dms_documents: "Searching documents",
	delegate_step: "Handing a step over",
};

export function ownTitle() {
	return __("Working on your request");
}

export function agentName(agentId) {
	return AGENT_NAMES[agentId] || agentId || "";
}

export function newBlock({ id, agent, title, brief = "", now = Date.now() }) {
	return {
		id,
		agent,
		title,
		brief,
		state: "working",
		reason: "",
		elapsedMs: null,
		startedAt: now,
		note: "",
		rows: [],
		collapsed: false,
	};
}

// The block a delegated-turn realtime message belongs to, headed "Logix · Validate Leave".
export function delegatedBlock(message, now = Date.now()) {
	const step = message.step?.element_name || message.step?.element_id || "";
	const name = agentName(message.agent);
	return newBlock({
		id: message.task,
		agent: message.agent,
		title: step ? `${name} · ${step}` : name,
		brief: message.brief || "",
		now,
	});
}

const FAILED_STATES = ["failed", "timed-out", "rejected", "canceled"];

// A block rebuilt from a stored delegated step: its saved log, then the task's own state when the log stops short.
export function blockFromEntry(entry) {
	const startedAt = Date.parse((entry.timestamp || "").replace(" ", "T")) || Date.now();
	const block = delegatedBlock({ task: entry.task, agent: entry.agent, step: entry.step, brief: entry.brief }, startedAt);
	if (entry.agent === OWN_AGENT) block.title = ownTitle();
	for (const record of entry.event_log || []) applyRecord(block, record);
	if (block.state === "working" && entry.state === "completed") {
		applyRecord(block, { kind: "status", state: "done", elapsedMs: entry.elapsed_ms });
	} else if (block.state === "working" && FAILED_STATES.includes(entry.state)) {
		applyRecord(block, { kind: "status", state: "failed", reason: entry.reason });
	}
	block.collapsed = block.state !== "working";
	return block;
}

function toolRow(block, id, name) {
	let row = block.rows.find((r) => r.kind === "tool" && r.id === id);
	if (!row) {
		row = { kind: "tool", id, name, state: "running", summary: "", elapsedMs: null };
		block.rows.push(row);
	}
	return row;
}

// Fold one event record (the shape live_events.py publishes) into its block.
export function applyRecord(block, record) {
	const { kind } = record;
	if (kind === "status") {
		block.state = record.state;
		block.reason = record.reason || "";
		if (record.state === "done") block.elapsedMs = record.elapsedMs ?? null;
		if (record.state !== "working") block.note = "";
	} else if (kind === "tool_start") {
		toolRow(block, record.toolCallId, record.toolCallName);
		if (block.agent === OWN_AGENT && OWN_TASKS[record.toolCallName]) block.title = __(OWN_TASKS[record.toolCallName]);
	} else if (kind === "tool_end") {
		const row = toolRow(block, record.toolCallId, record.toolCallName);
		row.state = "done";
		row.summary = record.summary || "";
		row.elapsedMs = record.elapsedMs ?? null;
	} else if (kind === "reasoning") {
		block.rows.push({ kind: "reasoning", text: record.text || "" });
	} else if (kind === "progress") {
		block.note = record.message || "";
	}
}

// A stream event of ProsAlly's own turn as the same record; null for events a block does not show.
export function recordFromStream(event) {
	const type = (event.type || "").toUpperCase();
	const id = event.toolCallId || event.tool_call_id;
	const name = event.toolCallName || event.tool_call_name || "";
	if ((type === "TOOL_CALL_START" || type === "TOOL_CALL_END") && id) {
		const kind = type === "TOOL_CALL_START" ? "tool_start" : "tool_end";
		return { kind, toolCallId: id, toolCallName: name, summary: event.summary, elapsedMs: event.elapsedMs };
	}
	if (type === "CUSTOM" && event.name === "onefm.reasoning") {
		return { kind: "reasoning", text: (event.value || {}).text || "" };
	}
	return null;
}

// Collapse every finished block except the one that just started.
export function collapseFinished(blocks, exceptId) {
	for (const block of blocks) {
		if (block.id !== exceptId && block.state !== "working") block.collapsed = true;
	}
}

export function stepCount(block) {
	return block.rows.filter((r) => r.kind === "tool").length;
}

// "0:29" for a running block.
export function clock(ms) {
	const total = Math.max(0, Math.floor(ms / 1000));
	return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

// "340 ms", "1.2 s", "34 s".
export function duration(ms) {
	if (ms == null) return "";
	if (ms < 1000) return `${Math.round(ms)} ms`;
	const seconds = ms / 1000;
	return seconds < 10 ? `${seconds.toFixed(1)} s` : `${Math.round(seconds)} s`;
}
