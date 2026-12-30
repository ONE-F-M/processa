const EXTENSION = "com.one-fm.processa";
const STATUS = {
	Success: "completed",
	Error: "failed",
	Running: "running",
	Suspended: "suspended",
};
const iso = (ms) => (ms === null ? undefined : new Date(ms).toISOString());

export function atifAction(step, tool, index) {
	let args;
	try {
		args = tool.args ? JSON.parse(tool.args) : undefined;
	} catch {
		args = tool.args;
	}
	return {
		action_id: tool.callId || `${step.raw.name}-${index + 1}`,
		type: "tool",
		name: tool.name,
		arguments: args,
		output: tool.result,
		extensions: {
			[EXTENSION]: {
				tool_source: tool.source || undefined,
				status: tool.status,
				outcome: tool.outcome || undefined,
			},
		},
	};
}

// One step as an ATIF v2.0 step record; fields Processa does not know are left out, never written as 0.
export function atifStep(model, step) {
	const { raw } = step;
	const { run } = model;
	const actions = step.tools.map((tool, index) => atifAction(step, tool, index));
	const content = [];
	if (raw.thinking) content.push({ type: "reasoning", text: raw.thinking });
	if (step.text) content.push({ type: "text", text: step.text });
	content.push(...actions.map((action) => ({ type: "action", action_id: action.action_id })));
	const isCall = step.kind !== "prompt";
	return {
		step_id: step.n,
		source: step.source.toLowerCase(),
		start_time: iso(step.start),
		end_time: step.timeKnown ? iso(step.start + step.durMs) : undefined,
		response_id: raw.response_id || undefined,
		stop_reason: raw.stop_reason || undefined,
		content,
		actions: actions.length ? actions : undefined,
		metrics: isCall
			? {
					input_tokens: step.inp,
					output_tokens: step.outp,
					cache_read_tokens: step.cacheRead || undefined,
					cache_write_tokens: step.cacheWrite || undefined,
					reasoning_tokens: raw.thinking_tokens || undefined,
					cost_usd: step.cost || undefined,
					cost_source: step.cost ? "estimated" : undefined,
					duration_ms: step.durMs || undefined,
				}
			: undefined,
		error: step.errorCode ? { code: step.errorCode, message: step.errorMessage } : undefined,
		extensions: {
			[EXTENSION]: {
				step_kind: raw.step_kind,
				step_index: raw.step_index,
				provider: isCall ? run.provider || undefined : undefined,
				backend: isCall ? run.backend || undefined : undefined,
				model_latency_ms: raw.model_latency_ms || undefined,
				cost_split: isCall
					? {
							input: raw.input_cost,
							output: raw.output_cost,
							cache_read: raw.cache_read_cost,
							cache_write: raw.cache_write_cost,
						}
					: undefined,
				retry_count: isCall ? run.retry_count : undefined,
				correlation_id: isCall ? run.correlation_id || undefined : undefined,
				provider_stop_reason: raw.provider_stop_reason || undefined,
			},
		},
	};
}

// The run as an ATIF v2.0 trajectory header; the steps follow it, one record a line, in the file.
export function atifTrajectory(model) {
	const { run } = model;
	const costKnown = (run.estimated_cost ?? null) !== null;
	return {
		schema_version: "ATIF-v2.0",
		schema_kind: "trajectory",
		session_id: run.instance || undefined,
		trajectory_id: run.name,
		title: run.bpmn_label || undefined,
		agent: {
			name: run.agent_configuration || undefined,
			model: { name: run.model || undefined, provider: run.provider || undefined },
		},
		status: STATUS[run.status],
		first_step_id: model.count ? 1 : undefined,
		parent_trajectory_id: run.parent_run || undefined,
		parent_reason: run.parent_run ? "subagent" : undefined,
		child_trajectory_ids: model.children.length ? model.children.map((c) => c.id) : undefined,
		final_metrics: {
			total_steps: model.count,
			total_llm_calls: model.calls.length,
			total_input_tokens: run.total_prompt_tokens || undefined,
			total_output_tokens: run.total_completion_tokens || undefined,
			total_cache_read_tokens: run.total_cache_read_tokens || undefined,
			total_cache_write_tokens: run.total_cache_write_tokens || undefined,
			total_cost_usd: costKnown ? run.estimated_cost : undefined,
			cost_source: costKnown ? "estimated" : undefined,
			total_duration_ms: run.duration_ms || undefined,
		},
		extensions: {
			[EXTENSION]: {
				instance: run.instance || undefined,
				process_model: run.process_model || undefined,
				bpmn_id: run.bpmn_id || undefined,
				origin: run.origin || undefined,
				goal_completion: run.goal_completion || undefined,
				human_wait_ms: run.human_wait_ms || undefined,
				queue_wait_ms: run.queue_wait_ms || undefined,
				effort: run.effort || undefined,
			},
		},
	};
}

export function atifFile(model) {
	return [atifTrajectory(model), ...model.steps.map((step) => atifStep(model, step))]
		.map((record) => JSON.stringify(record))
		.join("\n");
}

export function flattenFields(record, prefix = "") {
	return Object.entries(record).flatMap(([key, value]) => {
		if (value === undefined || key === "schema_version" || key === "trajectory_id") return [];
		if (value && typeof value === "object" && !Array.isArray(value))
			return flattenFields(value, `${prefix}${key}.`);
		return [
			{
				key: `${prefix}${key}`,
				value: Array.isArray(value) ? value.join(", ") : String(value),
			},
		];
	});
}
