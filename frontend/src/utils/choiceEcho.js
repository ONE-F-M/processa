// Copyright (c) 2026, one-fm and contributors
// A choice card whose prompt repeats the reply bubble just above it.

// Keep only the buttons when the prompt is the text that already streamed as the preceding bubble.
export function withoutEchoedPrompt(items, value) {
	const last = items[items.length - 1];
	const echoed = last && last.kind === "agent" && (value.prompt || "").trim() === (last.text || "").trim();
	return echoed ? { ...value, prompt: "" } : value;
}
