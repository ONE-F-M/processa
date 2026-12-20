// Copyright (c) 2026, one-fm and contributors
// Transcript items for the cards a delegated step proposed, each tied to its task and its place among cards of its name.

export function cardItems({ task, proposals, ts }) {
	const seen = {};
	return (proposals || []).map((proposal) => {
		const ordinal = (seen[proposal.name] = (seen[proposal.name] ?? -1) + 1);
		return {
			kind: "custom",
			name: proposal.name,
			value: proposal.value,
			task,
			ordinal,
			doneAction: proposal.state || "",
			restored: Boolean(proposal.state),
			ts,
		};
	});
}
