// Heat scale for the repeat-count (×N) markers on the instance diagram.
//
// The scale is absolute: a shape's colour depends only on how many times it
// ran, never on what other shapes in the same instance did. That keeps the
// legend true — ×2 is the same yellow in every instance.
//
//   count 1   -> null (plain "Completed" green, no badge)
//   count 2   -> level 2 (yellow)
//   count 3   -> level 3 (orange)
//   count 4+  -> level 4 (red)
//
// Level 1 is never returned: a repeat must not look like a single pass.
// Task traversals, AI tool calls and gateways all use this one scale.

export const MAX_HEAT_LEVEL = 4

export function heatFor(count) {
	if (!(count > 1)) return null
	const level = Math.min(MAX_HEAT_LEVEL, Math.floor(count))
	return { level, badgeClass: `heatmap-badge heat-${level}` }
}

// Heat for a sequence flow between two shapes. The engine counts how often
// each shape ran, not each flow, so a flow can have run at most as often as
// the less-run of its two ends: that lower count picks the colour, on the
// same scale as the shapes. Returns null (plain "Completed" green) when
// either end ran once or not at all.
export function flowHeatFor(srcCount, tgtCount) {
	if (!(srcCount > 1 && tgtCount > 1)) return null
	return heatFor(Math.min(srcCount, tgtCount))
}
